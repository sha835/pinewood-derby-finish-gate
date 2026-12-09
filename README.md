
# Pinewood Derby Finish Gate & Race Management System

An independently developed hardware and software system that transforms a two-lane Pinewood Derby track into an electronically timed race and tournament management platform.

## Project Background

This project began with a relatively straightforward challenge: electronically determining which car crossed the finish line first during a Cub Scout Pinewood Derby.

What started as a finish-line sensor evolved into an integrated system encompassing embedded electronics, race timing, hardware communication, tournament scheduling, data management, LED displays, and browser-based interfaces.

Rather than purchasing a commercial solution, I wanted to explore whether I could independently design and build a system tailored to our needs.

## System Architecture

```mermaid
flowchart TD
    A[Start Gate Switch] --> C[Arduino Uno]
    B[Infrared Break-Beam Sensors] --> C
    C --> D[Winner Indicator LEDs]
    C -->|USB Serial / JSON| E[Raspberry Pi 5]
    E --> F[Race Listener]
    F --> G[RGB LED Matrix]
    F --> H[Results and Event Logs]
    H --> I[Tournament Manager]
    I --> J[Schedules and Tournament State]
    J --> F
    J --> K[Browser Bracket Display]
    L[Web Operator Interface] --> M[Process and Racer Management]
    M --> F
    M --> I
```

## Implemented Features

### Electronic Race Timing

- Independent infrared finish detection for two lanes.
- Physical start-gate switch integration.
- Interrupt-driven timing using microsecond timestamps.
- Automatic winner determination.
- Lane-specific LED winner indicators.
- Sensor and switch debounce.
- Race-state management.
- Failsafe timeouts and DNF handling.

### Race Data Processing

- Structured JSON communication between the Arduino and Raspberry Pi.
- Real-time race event processing.
- Elapsed-time calculations.
- Physical and scale-equivalent speed calculations.
- CSV results logging.
- JSON-based event logging.

### Tournament Management

- Double-elimination tournament brackets.
- Automated race scheduling.
- Winner and loser advancement.
- Lane alternation.
- Persistent tournament state.
- Current and upcoming heat assignments.

### Operator and Spectator Interfaces

- Browser-based race management interface.
- Racer registration and management.
- Centralized application process management.
- Browser-based tournament bracket visualization.
- RGB LED matrix displays showing:
  - Racer information
  - Live race timing
  - Race results
  - Calculated speeds
  - Upcoming heats

## Engineering and Design Decisions

The system separates time-sensitive hardware operations from higher-level application logic.

The Arduino is responsible for detecting physical events and recording timing information. The Raspberry Pi handles data processing, tournament management, visualization, and operator interaction.

This architecture allows the timing subsystem to operate independently of browser interfaces and display workloads.

Development also required addressing practical challenges including:

- Sensor positioning and physical track constraints.
- Reliable detection of start and finish events.
- Switch bounce and duplicate events.
- Communication between hardware and software.
- Incomplete races and timeout handling.
- Synchronization between independent software components.
- Tournament scheduling and equitable lane assignments.

## AI-Assisted Development

I independently developed this project using AI extensively as a research, development, and troubleshooting partner.

AI helped me:

- Research unfamiliar electronic components and technologies.
- Evaluate alternative hardware and software architectures.
- Develop Arduino firmware and Python applications.
- Design structured communication between system components.
- Develop tournament algorithms and browser-based interfaces.
- Investigate errors and troubleshoot integration problems.
- Refine and improve existing implementations.

My responsibility was to define the requirements, make architectural decisions, assemble the hardware, evaluate proposed solutions, and determine whether they addressed the actual problem.

The project required repeatedly moving between physical observations, technical documentation, software development, and troubleshooting.

AI was particularly valuable in allowing me to work across several technical disciplines without formal training in electrical engineering or software development.

Rather than treating AI-generated output as inherently correct, I approached it as a proposed solution requiring evaluation, verification, and refinement.

This project demonstrates how curiosity, independent learning, systems thinking, experimentation, and AI-assisted development can turn an idea into a tangible solution.

## Technology Stack

### Hardware

- Arduino Uno
- Raspberry Pi 5
- Infrared break-beam sensors
- RGB LED matrix panels
- Physical start-gate switch
- LED winner indicators

### Software

- Arduino C/C++
- Python 3
- HTML
- JavaScript
- JSON
- CSV
- USB serial communication
- PinChangeInterrupt
- pySerial
- Pillow
- Raspberry Pi RGB LED Matrix libraries

## Source Code Guide

| Component | Source |
|---|---|
| Arduino timing firmware | [DerbyTimerStartSwitch.ino](DerbyTimerStartSwitch/DerbyTimerStartSwitch.ino) |
| Race event processing | [race_listener.py](scripts/race_listener.py) |
| LED matrix display | [derby_display.py](scripts/derby_display.py) |
| Tournament management | [tourney_manager.py](scripts/tourney_manager.py) |
| Unified system control | [derby_control.py](scripts/derby_control.py) |
| Web interface server | [derby_gui_server.py](scripts/derby_gui_server.py) |
| Operator interface | [derby_gui.html](scripts/derby_gui.html) |
| Tournament bracket display | [bracket_view.html](scripts/bracket_view.html) |

## Project Status

This repository documents an independently developed, hardware-specific project rather than a packaged commercial product.

The source code contains implementations of the core timing, display, tournament, and control systems. Hardware-specific configuration, local file paths, dependencies, and calibration may require adjustment for other installations.

Microsecond timestamp resolution should not be interpreted as independently verified measurement accuracy.

Future development opportunities include:

- Improved installation and configuration portability.
- Expanded hardware calibration documentation.
- Automated software testing.
- Additional race formats.
- Photo capture and finish-line visualization.

## About the Developer

James Michael Steele

My professional background is in executive leadership, business operations, strategic execution, and organizational development.

My personal interests include electronics, home automation, self-hosted infrastructure, software integration, data analysis, and AI-assisted development.

I enjoy identifying problems, learning unfamiliar technologies, questioning established assumptions, and building practical solutions.
