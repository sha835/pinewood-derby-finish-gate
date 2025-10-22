# Pinewood Derby Finish Line System

**Hardware:** Arduino Uno + IR break-beam sensors + LEDs + Raspberry Pi 5  
**Software:** Arduino (sensors/LEDs, serial), Python (race listener, display), optional camera

## Features
- Detects first car via IR break-beam sensors
- Lights lane indicator LED for the winning lane
- Sends race results to a Raspberry Pi for display/logging
- (Planned) Photo capture + 1:24 scaled "real car" MPH display

## Repo Structure
arduino/              # Arduino sketches (sensors, LED, serial)
python/               # Python scripts (listener, display)
docs/                 # How-tos, calibration notes
hardware_diagrams/    # Wiring diagrams, pinouts
images/               # Build photos, screenshots

## Quick Start (Pi)
1. Install Python deps (if any): `pip install -r python/requirements.txt`
2. Run listener: `python python/race_listener.py`
3. Calibrate sensors & verify LED indicators

## Wiring & Calibration
- IR emitters above the track; receivers below (existing notches)
- Store calibration results in `docs/calibration.md`

## License
MIT (or your choice)
