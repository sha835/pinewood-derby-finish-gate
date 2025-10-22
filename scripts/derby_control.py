#!/usr/bin/env python3
"""
Pinewood Derby Control System - Unified Backend
This script manages all components of the derby system in one place.
"""

import os
import sys
import json
import time
import threading
import subprocess
import argparse
from pathlib import Path
from typing import Optional, Dict, List
import http.server
import socketserver

# ==================== CONFIGURATION ====================
class Config:
    """All system configuration in one place"""
    
    # Directories
    BASE_DIR = Path(__file__).parent
    DATA_DIR = BASE_DIR / "derby_data"
    
    # File paths
    RACERS_CSV = DATA_DIR / "racers.csv"
    STATE_JSON = DATA_DIR / "tourney_state.json"
    EVENTS_JSONL = DATA_DIR / "events.jsonl"
    HEATS_CSV = DATA_DIR / "heats.csv"
    HEATS_FULL_CSV = DATA_DIR / "heats_full.csv"
    ASSIGNMENTS_JSONL = DATA_DIR / "assignments.jsonl"
    NOW_RACING_JSON = DATA_DIR / "now_racing.json"
    
    # Hardware settings
    ARDUINO_PORT = "/dev/ttyACM0"
    ARDUINO_BAUD = 115200
    
    # Track settings
    TRACK_LENGTH_FT = 32.5
    SCALE_RATIO = 24.0
    
    # Display settings
    LED_BRIGHTNESS = 70
    RESULT_PAUSE_SECONDS = 3.0
    
    # Web server
    WEB_PORT = 8080


# ==================== SYSTEM STATUS MANAGER ====================
class SystemStatus:
    """Tracks status of all system components"""
    
    def __init__(self):
        self.arduino_connected = False
        self.led_display_active = False
        self.bracket_server_running = False
        self.tourney_manager_running = False
        self.race_listener_running = False
        
        self.current_heat = None
        self.total_racers = 0
        self.completed_heats = 0
        
    def to_dict(self):
        return {
            "arduino": "connected" if self.arduino_connected else "disconnected",
            "display": "active" if self.led_display_active else "inactive",
            "bracket": "running" if self.bracket_server_running else "stopped",
            "tourney_manager": "running" if self.tourney_manager_running else "stopped",
            "race_listener": "running" if self.race_listener_running else "stopped",
            "current_heat": self.current_heat,
            "total_racers": self.total_racers,
            "completed_heats": self.completed_heats
        }


# ==================== PROCESS MANAGER ====================
class ProcessManager:
    """Manages all background processes"""
    
    def __init__(self, config: Config, status: SystemStatus):
        self.config = config
        self.status = status
        self.processes: Dict[str, subprocess.Popen] = {}
        
    def start_bracket_server(self):
        """Start the web bracket viewer server"""
        print("🌐 Starting web bracket server...")
        try:
            # Serve from the data directory where HTML and JSON files are
            cmd = [
                sys.executable,
                "serve_bracket.py",
                "--dir", str(self.config.DATA_DIR),
                "--port", str(self.config.WEB_PORT)
            ]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.processes["bracket_server"] = proc
            self.status.bracket_server_running = True
            print(f"✓ Web bracket server started on http://localhost:{self.config.WEB_PORT}")
            print(f"  Open http://localhost:{self.config.WEB_PORT}/bracket_view.html to view")
            return True
        except Exception as e:
            print(f"✗ Failed to start bracket server: {e}")
            return False
    
    def start_tourney_manager(self):
        """Start the tournament manager process"""
        print("🏆 Starting tournament manager...")
        try:
            cmd = [
                sys.executable,
                "tourney_manager.py",
                "--racers", str(self.config.RACERS_CSV),
                "--outdir", str(self.config.DATA_DIR)
            ]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.processes["tourney_manager"] = proc
            self.status.tourney_manager_running = True
            print("✓ Tournament manager started")
            return True
        except Exception as e:
            print(f"✗ Failed to start tournament manager: {e}")
            return False
    
    def start_race_listener(self):
        """Start the race listener (Arduino + LED display)"""
        print("🏁 Starting race listener...")
        try:
            cmd = [
                sys.executable,
                "race_listener.py",
                "--port", self.config.ARDUINO_PORT,
                "--baud", str(self.config.ARDUINO_BAUD),
                "--pause", str(self.config.RESULT_PAUSE_SECONDS),
                "--verbose"
            ]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.processes["race_listener"] = proc
            self.status.race_listener_running = True
            self.status.led_display_active = True
            print("✓ Race listener started")
            return True
        except Exception as e:
            print(f"✗ Failed to start race listener: {e}")
            return False
    
    def stop_all(self):
        """Stop all managed processes"""
        print("\n🛑 Stopping all processes...")
        for name, proc in self.processes.items():
            try:
                proc.terminate()
                proc.wait(timeout=5)
                print(f"✓ Stopped {name}")
            except Exception as e:
                print(f"✗ Error stopping {name}: {e}")
                try:
                    proc.kill()
                except:
                    pass
        self.processes.clear()
        self.status.bracket_server_running = False
        self.status.tourney_manager_running = False
        self.status.race_listener_running = False
        self.status.led_display_active = False


# ==================== RACER MANAGER ====================
class RacerManager:
    """Handles racer registration and CSV file management"""
    
    def __init__(self, config: Config):
        self.config = config
        self.racers: List[Dict] = []
    
    def load_racers(self) -> bool:
        """Load racers from CSV file"""
        if not self.config.RACERS_CSV.exists():
            return False
        
        import csv
        try:
            with open(self.config.RACERS_CSV, 'r') as f:
                reader = csv.DictReader(f)
                self.racers = []
                for row in reader:
                    self.racers.append({
                        'name': row.get('name', '').strip(),
                        'rank': row.get('rank', '').strip()
                    })
            return True
        except Exception as e:
            print(f"Error loading racers: {e}")
            return False
    
    def save_racers(self) -> bool:
        """Save racers to CSV file"""
        import csv
        try:
            self.config.RACERS_CSV.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config.RACERS_CSV, 'w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=['name', 'rank'])
                writer.writeheader()
                for racer in self.racers:
                    writer.writerow(racer)
            return True
        except Exception as e:
            print(f"Error saving racers: {e}")
            return False
    
    def add_racer(self, name: str, rank: str = "") -> bool:
        """Add a new racer"""
        if not name.strip():
            return False
        self.racers.append({'name': name.strip(), 'rank': rank.strip()})
        return self.save_racers()
    
    def remove_racer(self, index: int) -> bool:
        """Remove a racer by index"""
        if 0 <= index < len(self.racers):
            self.racers.pop(index)
            return self.save_racers()
        return False
    
    def clear_all(self):
        """Clear all racers"""
        self.racers = []
        return self.save_racers()


# ==================== MAIN CONTROL SYSTEM ====================
class DerbyControl:
    """Main control system that coordinates everything"""
    
    def __init__(self):
        self.config = Config()
        self.status = SystemStatus()
        self.process_mgr = ProcessManager(self.config, self.status)
        self.racer_mgr = RacerManager(self.config)
        
        # Ensure data directory exists
        self.config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        
        # Copy bracket_view.html to data directory if it exists
        self._setup_web_files()
    
    def _setup_web_files(self):
        """Copy web files to data directory for serving"""
        bracket_html = self.config.BASE_DIR / "bracket_view.html"
        if bracket_html.exists():
            import shutil
            shutil.copy(bracket_html, self.config.DATA_DIR / "bracket_view.html")
    
    def initialize(self):
        """Initialize the system"""
        print("\n" + "="*60)
        print("🏁 PINEWOOD DERBY CONTROL SYSTEM")
        print("="*60 + "\n")
        
        # Load existing racers if available
        if self.racer_mgr.load_racers():
            print(f"✓ Loaded {len(self.racer_mgr.racers)} racers from file")
        else:
            print("ℹ No existing racer data found")
    
    def interactive_setup(self):
        """Interactive setup wizard for beginners"""
        print("\n📋 RACER REGISTRATION")
        print("-" * 60)
        print("Let's register racers for the tournament.")
        print("You'll need at least 2 racers to run a tournament.\n")
        
        while True:
            print(f"\nCurrently registered: {len(self.racer_mgr.racers)} racers")
            if self.racer_mgr.racers:
                for i, racer in enumerate(self.racer_mgr.racers, 1):
                    rank_str = f" ({racer['rank']})" if racer['rank'] else ""
                    print(f"  {i}. {racer['name']}{rank_str}")
            
            print("\nOptions:")
            print("  [A] Add a racer")
            print("  [R] Remove a racer")
            print("  [C] Continue to tournament")
            print("  [Q] Quit")
            
            choice = input("\nYour choice: ").strip().upper()
            
            if choice == 'A':
                name = input("Racer name: ").strip()
                rank = input("Rank (optional, e.g., Wolf, Bear): ").strip()
                if self.racer_mgr.add_racer(name, rank):
                    print(f"✓ Added {name}")
                else:
                    print("✗ Failed to add racer")
            
            elif choice == 'R':
                try:
                    idx = int(input("Racer number to remove: ")) - 1
                    if self.racer_mgr.remove_racer(idx):
                        print("✓ Racer removed")
                    else:
                        print("✗ Invalid racer number")
                except ValueError:
                    print("✗ Please enter a valid number")
            
            elif choice == 'C':
                if len(self.racer_mgr.racers) < 2:
                    print("\n✗ You need at least 2 racers to start a tournament!")
                    continue
                break
            
            elif choice == 'Q':
                print("\nExiting...")
                return False
        
        return True
    
    def start_tournament(self):
        """Start the complete tournament system"""
        print("\n" + "="*60)
        print("🚀 STARTING TOURNAMENT SYSTEM")
        print("="*60 + "\n")
        
        # Start bracket server
        if not self.process_mgr.start_bracket_server():
            print("Warning: Bracket server failed to start")
        time.sleep(1)
        
        # Start tournament manager
        if not self.process_mgr.start_tourney_manager():
            print("Error: Tournament manager failed to start")
            self.process_mgr.stop_all()
            return False
        time.sleep(2)
        
        # Start race listener
        if not self.process_mgr.start_race_listener():
            print("Error: Race listener failed to start")
            self.process_mgr.stop_all()
            return False
        
        print("\n" + "="*60)
        print("✓ ALL SYSTEMS RUNNING")
        print("="*60)
        print(f"\n📺 Web Bracket: http://localhost:{self.config.WEB_PORT}/bracket_view.html")
        print("🏁 LED Display: Active and waiting for gate press")
        print("\n💡 INSTRUCTIONS:")
        print("  1. Press the gate button on your track to arm the next heat")
        print("  2. Racer names will appear on the LED display")
        print("  3. Release the gate to start the race")
        print("  4. Times are recorded automatically")
        print("  5. Results appear on display and web bracket updates")
        print("\n  Press Ctrl+C to stop the tournament\n")
        
        return True
    
    def run(self):
        """Main run loop"""
        try:
            self.initialize()
            
            if not self.interactive_setup():
                return
            
            if not self.start_tournament():
                return
            
            # Keep running until interrupted
            while True:
                time.sleep(1)
                # Could add status monitoring here
        
        except KeyboardInterrupt:
            print("\n\n⚠️  Shutting down...")
        finally:
            self.process_mgr.stop_all()
            print("\n✓ All systems stopped. Goodbye!\n")


# ==================== COMMAND LINE INTERFACE ====================
def main():
    parser = argparse.ArgumentParser(
        description="Pinewood Derby Control System - Easy tournament management"
    )
    parser.add_argument(
        "--port", 
        type=int, 
        default=8080,
        help="Web server port for bracket viewer (default: 8080)"
    )
    parser.add_argument(
        "--arduino-port",
        default="/dev/ttyACM0",
        help="Arduino serial port (default: /dev/ttyACM0)"
    )
    parser.add_argument(
        "--quick-start",
        action="store_true",
        help="Skip interactive setup and use existing racers"
    )
    
    args = parser.parse_args()
    
    # Apply command line arguments
    Config.WEB_PORT = args.port
    Config.ARDUINO_PORT = args.arduino_port
    
    control = DerbyControl()
    
    if args.quick_start:
        # Load existing racers and start immediately
        if not control.racer_mgr.load_racers():
            print("Error: No existing racers found. Remove --quick-start to register racers.")
            return 1
        if len(control.racer_mgr.racers) < 2:
            print("Error: Need at least 2 racers. Remove --quick-start to register more.")
            return 1
        
        print(f"Quick start: Using {len(control.racer_mgr.racers)} registered racers")
        control.initialize()
        control.start_tournament()
        
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            control.process_mgr.stop_all()
    else:
        control.run()
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
