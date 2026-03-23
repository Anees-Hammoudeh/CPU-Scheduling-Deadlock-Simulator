"""
Anis DarHammouda 1230834
Leen Eideh 1230106
"""

from collections import deque
import re
import sys

# constants:
TIME_QUANTUM = 15
AGING_LIMIT = 10
MIN_PRIORITY = 0
MAX_PRIORITY = 20

# processes bursts
class Burst:
    def __init__(self, kind: str):
        self.kind = kind  # "CPU" or "IO"
        self.cpuActions = [] # RUN or R or F
        self.ioTime = 0

class Process:
    def __init__(self, pID: int, arrival: int, priority: int, bursts):
        self.pID = pID
        self.arrival = arrival
        self.originalPriority = priority
        self.priority = priority
        self.bursts = bursts #bursts for the process
        self.burstIndex = 0 #which burst now
        self.cpuActionIndex = 0 # which action in a cpu burst
        self.cpuActionRemaining = 0 # time left for runing
        self.waitTime = 0
        self.finishTime = None
        self.turnaroundTime = 0
        self.readyWaitCounter = 0 # timer when process in ready queue for aging
        self.allocation = {}  # {rID: count} (recourses that actually hold)
        self.blockedRequest = None  # (rID, count) or None
        self.killedByRecovery = False # flag for killed when deadlock

    def current_burst(self):
        if self.burstIndex >= len(self.bursts):
            return None
        return self.bursts[self.burstIndex]


# input parsing
def parse_resources(line: str):
    resources = {}
    pairs = re.findall(r"\[(\d+)\s*,\s*(\d+)\]", line)
    for rID, inst in pairs:
        resources[int(rID)] = int(inst)
    return resources


def parse_cpu_block(block_text: str):
    inside = block_text.strip()
    if inside.startswith("{") and inside.endswith("}"):
        inside = inside[1:-1].strip()

    tokens = re.findall(r"R\[\d+\s*,\s*\d+\]|F\[\d+\s*,\s*\d+\]|\d+", inside)
    actions = []
    for tok in tokens:
        tok = tok.strip()
        m = re.match(r"R\[(\d+)\s*,\s*(\d+)\]", tok)
        if m:
            actions.append(("R", int(m.group(1)), int(m.group(2))))
            continue

        m = re.match(r"F\[(\d+)\s*,\s*(\d+)\]", tok)
        if m:
            actions.append(("F", int(m.group(1)), int(m.group(2))))
            continue

        if tok.isdigit():
            actions.append(("RUN", int(tok)))
            continue

        raise ValueError(f"Unknown CPU action: {tok}")
    return actions


def parse_process_line(line: str):
    parts = line.strip().split()
    if len(parts) < 4:
        raise ValueError(f"Invalid process line (too short): {line}")

    pID = int(parts[0])
    arrival = int(parts[1])
    priority = int(parts[2])

    rest = " ".join(parts[3:])
    blocks = re.findall(r"(CPU\s*\{.*?\}|IO\s*\{.*?\})", rest)

    bursts = []
    for b in blocks:
        b = b.strip()
        if b.startswith("CPU"):
            br = Burst("CPU")
            inner = re.search(r"\{.*\}", b).group(0)
            br.cpuActions = parse_cpu_block(inner)
            bursts.append(br)
        else:
            br = Burst("IO")
            inner = re.search(r"\{.*\}", b).group(0)
            inner = inner[1:-1].strip()
            br.ioTime = int(inner) if inner else 0
            bursts.append(br)

    if not bursts or bursts[0].kind != "CPU" or bursts[-1].kind != "CPU":
        raise ValueError(f"Process {pID} must start and end with CPU burst")

    return Process(pID, arrival, priority, bursts)


def load_input(filename: str):
    with open(filename, "r") as f:
        lines = [ln.strip() for ln in f.readlines() if ln.strip()]

    if len(lines) < 2:
        raise ValueError("Input file must have resources line and at least one process")

    resources = parse_resources(lines[0])
    processes = [parse_process_line(ln) for ln in lines[1:]]
    processes.sort(key=lambda p: p.arrival)
    return resources, processes


# ready queue
# a queue for each priority
def make_ready_queues():  
    return {pr: deque() for pr in range(MIN_PRIORITY, MAX_PRIORITY + 1)}

#loops from 0 upwards to return first one that has processes
def highest_ready_priority(ready):
    for pr in range(MIN_PRIORITY, MAX_PRIORITY + 1):
        if ready[pr]:
            return pr
    return None


# deadlock detection & recovery
def detect_deadlock(allProcs, available):
    procs = [p for p in allProcs if p.finishTime is None] #get all processes that not finished
    if not procs:
        return []

    rIDs = list(available.keys()) # available resources units IDs
    work = dict(available) # work is copy of available resources used for simulation
    finish = {}   # finish[pid], True if process can finish
    Request = {}  # Request[pid][rid],how many units pid is requesting
    alloc = {}    # alloc[pid][rid],how many units pid is holding
    
    # build allocation and request matrices
    for p in procs:
        # allocation vector for this process
        alloc_p = {rID: p.allocation.get(rID, 0) for rID in rIDs}
        alloc[p.pID] = alloc_p

        # if the process holds no resources at all, mark it as finishable
        finish[p.pID] = (not any(alloc_p[rID] != 0 for rID in rIDs))
        
        # request vector default request is 0 for all resources
        Req_p = {rID: 0 for rID in rIDs}
        # if process is blocked it requests some resource (rid, k)
        if p.blockedRequest:
            rID, k = p.blockedRequest
            Req_p[rID] = k

        Request[p.pID] = Req_p

    # keep trying to find a process that can finish using current work[]
    changed = True
    while changed:
        changed = False
        for p in procs:
            if finish[p.pID]: 
                continue

            # check if this process requests can be satisfied by work
            can_proceed = True
            for rID in rIDs:
                if Request[p.pID][rID] > work[rID]:
                    can_proceed = False
                    break

            # if it can proceed pretend it finishes and releases its allocated resources
            if can_proceed:
                for rID in rIDs:
                    work[rID] += alloc[p.pID][rID]
                finish[p.pID] = True
                changed = True # we made progress so loop again

    return [pID for pID, fin in finish.items() if not fin]  # any process still not finishable is considered deadlocked


def recover_from_deadlock(allProcs, dead_pIDs, available, log, t,
                          ready, waiting_res, io_list, running_ref):
    deadlocked = [p for p in allProcs if p.finishTime is None and p.pID in dead_pIDs]
    if not deadlocked:
        return None

    # Lowest priority = numerically largest
    deadlocked.sort(key=lambda p: (p.priority, p.pID), reverse=True)
    victim = deadlocked[0]

    if running_ref[0] is victim:
        running_ref[0] = None
        running_ref[1] = 0

    for pr in range(MIN_PRIORITY, MAX_PRIORITY + 1):
        ready[pr] = deque([p for p in ready[pr] if p is not victim])

    waiting_res = deque([p for p in waiting_res if p is not victim])
    io_list = [(p, endt) for (p, endt) in io_list if p is not victim]

    for rID, cnt in list(victim.allocation.items()):
        available[rID] = available.get(rID, 0) + cnt
    victim.allocation.clear()

    victim.blockedRequest = None
    victim.killedByRecovery = True
    victim.finishTime = t

    log.append(f"Deadlock detected at time {t}: with processes {dead_pIDs} deadlocked")
    log.append(f"Recovery at time {t}: Terminated P{victim.pID} with priority={victim.priority}")

    return waiting_res, io_list, victim


# main simulation
def simulate(resources, processes):

    available = dict(resources) # copy resources dict (we will change it during simulation)
    ready = make_ready_queues()# ready queues: one queue for each priority level
    waiting_res = deque() # processes blocked waiting for resources
    io_list = [] # list of (process, io end time)

    allProcs = processes[:] # copy list of processes (active list)
    t = 0
    idx_arrival = 0 # pointer to next process that will arrive
    running = None 
    quantum_left = 0 
    Rueue_later = None  # process to push back to ready at start of next tick (requeue)
    rrActive = False # RR counts only if a same-priority competitor is waiting
    gantt = [] # list of (start, end, label) for Gantt chart
    deadlog = [] # list of deadlock messages

    # ensure priority stays between min and max priority
    def clamp_priority(p):
        p.priority = max(MIN_PRIORITY, min(MAX_PRIORITY, p.priority))

    def push_ready(p):
        clamp_priority(p)
        p.readyWaitCounter = 0 
        ready[p.priority].append(p)#append to end of that priority queue

    # function for record CPU execution in gantt chart
    def log_gantt(label, start, end):
        if gantt and gantt[-1][2] == label and gantt[-1][1] == start:
            gantt[-1] = (gantt[-1][0], end, label)  # extend previous segment
        else:
            gantt.append((start, end, label)) # create new segment

    # try once to grant blocked resource requests
    def grant_blocked_resources_once():
        nonlocal waiting_res #reassign waiting_res inside this function
        still_waiting = deque() # new queue for processes that remain blocked

        while waiting_res:            
            p = waiting_res.popleft() 
            if p.finishTime is not None:
                continue

            rID, k = p.blockedRequest

            if available.get(rID, 0) >= k:
                available[rID] -= k
                p.allocation[rID] = p.allocation.get(rID, 0) + k
                p.blockedRequest = None
                push_ready(p) # now it ready to run again
            else:
                still_waiting.append(p) # still blocked so keep it

        waiting_res = still_waiting    # replace waiting_res with updated queue

    def detect_and_recover_deadlock(now_t):
        nonlocal running, quantum_left, waiting_res, io_list, Rueue_later, rrActive
        if not waiting_res:
            return False# if no blocked processes then deadlock cannot habben

        dead_pIDs = detect_deadlock(allProcs, available)
        if not dead_pIDs:
            return False
        
        running_ref = [running, quantum_left] # running_ref is used so recovery can stop the running process if it is killed
        updated = recover_from_deadlock(allProcs, dead_pIDs, available, deadlog, now_t,ready, waiting_res, io_list, running_ref)

        running, quantum_left = running_ref[0], running_ref[1]#update runing state in case victim was running

        if updated is not None:
            waiting_res, io_list, victim = updated
            
            if Rueue_later is victim:# if the victim was going to be requeued cancel that
                Rueue_later = None
           
            if running is None: 
                rrActive = False

            grant_blocked_resources_once()# after releasing victim resources, try to unblock others
        return True

    def load_until_run_or_block(p, now):
        while True:
            cb = p.current_burst()
            # case 1: process finished all bursts
            if cb is None:
                for rID, cnt in list(p.allocation.items()):
                    available[rID] = available.get(rID, 0) + cnt
                p.allocation.clear()
                p.blockedRequest = None
                p.finishTime = now
                return "DONE"
            
            # Case 2: current burst is IO
            if cb.kind == "IO":
                io_list.append((p, now + cb.ioTime))
                return "IO"
            # Case 3: CPU burst actions finished, move to next burst
            if p.cpuActionIndex >= len(cb.cpuActions):
                p.burstIndex += 1
                p.cpuActionIndex = 0
                p.cpuActionRemaining = 0
                continue
            # case 4: fetch next CPU action        
            action = cb.cpuActions[p.cpuActionIndex]
            p.cpuActionIndex += 1

            if action[0] == "RUN":
                p.cpuActionRemaining = action[1]# set how many CPU time units to run
                return "RUN"

            if action[0] == "R":
                rID, k = action[1], action[2]
                # if enough units avalable allocate and contunue processing next action
                if available.get(rID, 0) >= k:
                    available[rID] -= k
                    p.allocation[rID] = p.allocation.get(rID, 0) + k
                    continue
                else:
                    p.blockedRequest = (rID, k)
                    waiting_res.append(p)
                    return "BLOCK"
                
            # Action: F (release resource)
            if action[0] == "F":
                rID, k = action[1], action[2]
                held = p.allocation.get(rID, 0)
                release = min(held, k) # cannot release more than held
                new_held = held - release
                if new_held <= 0:
                    p.allocation.pop(rID, None)
                else:
                    p.allocation[rID] = new_held
                available[rID] = available.get(rID, 0) + release
                continue

    def preempt_if_needed():
        nonlocal running, quantum_left, rrActive
        best_pr = highest_ready_priority(ready)
        if running is not None and best_pr is not None and best_pr < running.priority:
            push_ready(running)
            running = None
            quantum_left = 0
            rrActive = False

    def update_rr_state_and_reset_if_needed():
        nonlocal rrActive, quantum_left
        if running is None:
            rrActive = False
            return
        competitor_now = (len(ready[running.priority]) > 0)
        if (not rrActive) and competitor_now:
            quantum_left = TIME_QUANTUM
        rrActive = competitor_now
        if not rrActive:
            quantum_left = TIME_QUANTUM

    MAX_TIME = 200000

    while not all(p.finishTime is not None for p in allProcs):
        if t > MAX_TIME:
            raise RuntimeError("Simulation exceeded time limit")

        # arrivals
        while idx_arrival < len(allProcs) and allProcs[idx_arrival].arrival == t:
            push_ready(allProcs[idx_arrival])
            idx_arrival += 1

        # IO completions
        new_io = []
        for (p, end_time) in io_list:
            if p.finishTime is not None:
                continue
            if t >= end_time:
                p.burstIndex += 1
                p.priority = p.originalPriority
                push_ready(p)
            else:
                new_io.append((p, end_time))
        io_list = new_io

        # grant blocked
        grant_blocked_resources_once()

        # Deadlock check at start of tick
        detect_and_recover_deadlock(t)
    
        # Rueue later
        if Rueue_later is not None:
            if Rueue_later.finishTime is None:
                push_ready(Rueue_later)
            Rueue_later = None

        #preempt
        preempt_if_needed()

        # Execute
        did_execute_cpu = False
        executed_label = "IDLE"

        while True:
            if running is None:
                pr = highest_ready_priority(ready)
                if pr is not None:
                    running = ready[pr].popleft()
                    quantum_left = TIME_QUANTUM
                    rrActive = (len(ready[running.priority]) > 0)

            if running is None:
                break

            update_rr_state_and_reset_if_needed()

            if running.cpuActionRemaining == 0:
                result = load_until_run_or_block(running, t)
                if result == "BLOCK":
                    running = None
                    quantum_left = 0
                    rrActive = False
                    detect_and_recover_deadlock(t)  # detect at time t (e.g., 63 not 64)
                    continue
                if result in ("DONE", "IO"):
                    running = None
                    quantum_left = 0
                    rrActive = False
                    continue

            # consume 1 CPU
            did_execute_cpu = True
            executed_label = f"P{running.pID}"

            running.cpuActionRemaining -= 1
            if rrActive:
                quantum_left -= 1

            if running.cpuActionRemaining == 0:
                result = load_until_run_or_block(running, t + 1)
                if result == "BLOCK":
                    running = None
                    quantum_left = 0
                    rrActive = False
                    detect_and_recover_deadlock(t + 1)
                elif result in ("DONE", "IO"):
                    running = None
                    quantum_left = 0
                    rrActive = False

            if running is not None and rrActive and quantum_left == 0:
                Rueue_later = running
                running = None
                quantum_left = 0
                rrActive = False

            break

        log_gantt(executed_label if did_execute_cpu else "IDLE", t, t + 1)

        # aging 
        for pr in range(MIN_PRIORITY, MAX_PRIORITY + 1):
            q = ready[pr]
            n = len(q)
            for _ in range(n):
                p = q.popleft()
                if p.finishTime is not None:
                    continue

                p.waitTime += 1
                p.readyWaitCounter += 1

                if p.readyWaitCounter >= AGING_LIMIT and p.priority > MIN_PRIORITY:
                    p.priority -= 1
                    p.readyWaitCounter = 0
                    clamp_priority(p)
                    ready[p.priority].append(p)
                else:
                    q.append(p)        

        preempt_if_needed()
        t += 1

    # metrics
    for p in allProcs:
        if p.finishTime is not None:
            p.turnaroundTime = p.finishTime - p.arrival

    avg_wait = sum(p.waitTime for p in allProcs) / len(allProcs)
    avg_tat = sum(p.turnaroundTime for p in allProcs) / len(allProcs)

    # trim gantt
    max_finish = max(p.finishTime for p in allProcs if p.finishTime is not None)
    if gantt:
        s, e, lab = gantt[-1]
        if s >= max_finish:
            gantt.pop()
        elif e > max_finish:
            gantt[-1] = (s, max_finish, lab)
    gantt = [(s, e, lab) for (s, e, lab) in gantt if e > s]

    return gantt, allProcs, deadlog, avg_wait, avg_tat


# output
def print_gantt(gantt):
    print("\n" + "=" * 70)
    print("                Gantt Chart")
    print("=" * 70)
    for start, end, label in gantt:
        duration = end - start
        print(f"{start:>5} -> {end:<5} : {label:<10} ({duration} units)")
    print("=" * 70)


def print_results(procs, avg_wait, avg_tat, deadlog):
    
    print(f"{'Average waiting time:':<25} {avg_wait:.2f}")
    print(f"{'Average turnaround time:':<25} {avg_tat:.2f}")
    print("=" * 70)
    print("Deadlock report")
    print("=" * 70)
    if not deadlog:
        print("No deadlocks detected.")
    else:
        for entry in deadlog:
            print(entry)
    print("=" * 70)
    print("            Process statics")
    print("=" * 70)
    print(f"{'pID':<6} {'Arrival':<10} {'Finish':<10} {'Waiting':<10} {'Turnaround':<12} {'Status'}")
    print("-" * 70)
    for p in sorted(procs, key=lambda x: x.pID):
        status = "Killed" if p.killedByRecovery else "Completed"
        print(f"P{p.pID:<5} {p.arrival:<10} {p.finishTime:<10} "f"{p.waitTime:<10} {p.turnaroundTime:<12} {status}")
    print("-" * 70)

# Main
def main():
    if len(sys.argv) < 2:
        print("Usage: python main.py <input_file>")
        print("Example: python main.py input.txt")
        return

    filename = sys.argv[1]
    try:
        resources, processes = load_input(filename)

        print("               CPU SCHEDULER SIMULATION")
        print("=" * 70)
        print(f"Resources: {resources}")
        print(f"Processes: {len(processes)}")
        print(f"Time Quantum: {TIME_QUANTUM}")
        print(f"Aging Threshold: {AGING_LIMIT} time units")

        gantt, procs, deadlog, avg_wait, avg_tat = simulate(resources, processes)
        print_gantt(gantt)
        print_results(procs, avg_wait, avg_tat, deadlog)
    except FileNotFoundError:
        print(f"Error: File '{filename}' not found")
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
