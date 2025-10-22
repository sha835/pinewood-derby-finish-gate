# Pinewood Derby Finish Line System

**Hardware:** Arduino Uno + IR break-beam sensors + LEDs + Raspberry Pi 5  
**Software:** Arduino sketch (sensors/LEDs), Python (race listener, display), optional camera

## Features
- Detects first car to finish via IR break-beam sensors
- Lights lane indicator LED for the winner
- Sends race results to a Pi (Python) for display/logging
- (Planned) Photo capture + speed display

## Repo Structure

arduino/ # Arduino sketches (sensors, LED, serial)
python/ # Python scripts (listener, display)
docs/ # How-tos, calibration notes
hardware_diagrams/ # Wiring diagrams, pinouts
images/ # Build photos, screenshots

## Quick Start (Pi)
1. Install Python deps (if any): `pip install -r python/requirements.txt`
2. Run listener: `python python/race_listener.py`
3. Calibrate sensors & verify LED indicators

## Wiring & Calibration
- IR emitters above track; receivers below (per your notches)
- Store calibration results in `docs/calibration.md`

## License
MIT (or your choice)
# pinewood-derby-finish-gate
# pinewood-derby-finish-gate
