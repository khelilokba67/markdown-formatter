"""Starter text shown on first launch, so the window already demonstrates what the converter does."""

SAMPLE = """Operating Systems Course Notes

Author: Okba, notes at www.example.com/os and mail okba@example.com.

INTRODUCTION

An operating system manages hardware and provides services to programs. This paragraph is
hard-wrapped, so the converter joins these lines into one flowing paragraph.

1. Processes

A process is a program in execution.

1.1 Process states

- Ready
- Running
    - Preempted
    - Blocked on I/O
- Terminated

1.2 Scheduling table

Algorithm    Avg wait    Preemptive
FCFS         12.5        no
SJF          7.2         no
Round Robin  9.8         yes

Note: Round Robin needs a good time quantum value.

2. Example code

    #include <stdio.h>
    int main(void) {
        printf("hello\\n");
        return 0;
    }

Conclusion

Processes are the core abstraction.
"""  # plain text with a title, headings, a nested list, a table, a note and an indented code block
