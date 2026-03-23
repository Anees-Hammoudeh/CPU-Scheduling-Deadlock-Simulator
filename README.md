# CPU Scheduling and Deadlock Detection Simulator

This project simulates a CPU scheduling system with resource allocation
and deadlock detection.

Developed for the **Operating Systems course (ENCS3390)** at Birzeit
University.

## System Overview

The simulator models a system with: - A single CPU - Multiple
processes - Multiple resource types with several instances - CPU bursts
and I/O bursts - Resource requests and releases

The simulation continues until all processes terminate.

## Scheduling Algorithm

The scheduler implements:

-   Preemptive Priority Scheduling
-   Round Robin for processes with equal priority
-   Time Quantum = 15

Lower numerical priority values indicate higher priority.

## Key Features

### CPU Scheduling

-   Priority-based scheduling
-   Round-robin execution for equal priorities
-   Ready queues organized by priority

### Aging

To prevent starvation, a process waiting in the ready queue for **10
time units** gets its priority improved.

### Deadlock Detection

The system periodically checks for deadlocks using information about: -
Resource allocation - Resource requests - Available resources

### Deadlock Recovery

If a deadlock is detected: - A victim process is selected - The process
is terminated - Its resources are released - Simulation continues

### Simulation Output

The program produces: - Gantt chart for CPU execution timeline - Average
waiting time - Average turnaround time - Deadlock detection reports -
Process statistics

## Example Gantt Chart

    0 -> 10 : P0
    10 -> 18 : P1
    18 -> 20 : P0
    20 -> 26 : P2

## Input Format

Example input file:

    [1,5], [2,3]

    0 0 1 CPU {R[1,2], 50, F[1,1], 20}
    1 5 1 CPU {20} IO{30} CPU{20}

## Technologies Used

-   Python
-   Scheduling algorithms
-   Deadlock detection algorithms
-   Queue and resource management

## Author

Anees Hammoudeh\
Computer Engineering Student -- Birzeit University
