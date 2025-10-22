#!/usr/bin/env python3
"""
Pinewood Derby Web GUI Server
Provides a web-based control interface accessible via browser
Perfect for SSH access - just forward port or access via Pi's IP
"""

import os
import sys
import json
import time
import threading
import subprocess
import csv
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import signal

# ==================== CONFIGURATION ====================
class Config:
    BASE_DIR = Path(__file__).parent
    DATA_DIR = BASE_DIR / "derby_data"
    
    RACERS_CSV = DATA_DIR / "racers.csv"
    STATE_JSON = DATA_DIR / "tourney_state.json"
    EVENTS_JSONL = DATA_DIR / "events.jsonl"
    HEATS_FULL_CSV = DATA_DIR / "heats_full.csv"
    
    ARDUINO_PORT = "/dev/ttyACM0"
    ARDUINO_BAUD = 115200
    WEB_PORT = 8080
    GUI_PORT = 5000

# ==================== PROCESS MANAGER ====================
class ProcessManager:
    def __init__(self):
        self.processes = {}
        self.status = {
            "tourney_manager": False,
            "race_listener": False,
            "bracket_server": False
        }
        
    def start_bracket_server(self):
        try:
            Config.DATA_DIR.mkdir(parents=True, exist_ok=True)
            bracket_src = Config.BASE_DIR / "bracket_view.html"
            bracket_dst = Config.DATA_DIR / "bracket_view.html"
            if bracket_src.exists():
                import shutil
                shutil.copy(bracket_src, bracket_dst)
            
            cmd = [sys.executable, str(Config.BASE_DIR / "serve_bracket.py"), 
                   "--dir", str(Config.DATA_DIR), "--port", str(Config.WEB_PORT)]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.processes["bracket_server"] = proc
            self.status["bracket_server"] = True
            return True, "Bracket server started"
        except Exception as e:
            return False, f"Failed to start bracket server: {e}"
    
    def start_tourney_manager(self):
        try:
            if not Config.RACERS_CSV.exists():
                return False, "No racers registered yet"
            
            cmd = [sys.executable, str(Config.BASE_DIR / "tourney_manager.py"),
                   "--racers", str(Config.RACERS_CSV),
                   "--outdir", str(Config.DATA_DIR)]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.processes["tourney_manager"] = proc
            self.status["tourney_manager"] = True
            return True, "Tournament manager started"
        except Exception as e:
            return False, f"Failed to start tournament manager: {e}"
    
    def start_race_listener(self):
        try:
            cmd = [sys.executable, str(Config.BASE_DIR / "race_listener.py"),
                   "--port", Config.ARDUINO_PORT,
                   "--baud", str(Config.ARDUINO_BAUD),
                   "--verbose"]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.processes["race_listener"] = proc
            self.status["race_listener"] = True
            return True, "Race listener started"
        except Exception as e:
            return False, f"Failed to start race listener: {e}"
    
    def stop_all(self):
        for name, proc in self.processes.items():
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except:
                try:
                    proc.kill()
                except:
                    pass
        self.processes.clear()
        self.status = {k: False for k in self.status}
        return True, "All processes stopped"
    
    def get_status(self):
        for name, proc in list(self.processes.items()):
            if proc.poll() is not None:
                self.status[name] = False
                del self.processes[name]
        return self.status

# ==================== RACER MANAGER ====================
class RacerManager:
    def __init__(self):
        Config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    
    def get_racers(self):
        if not Config.RACERS_CSV.exists():
            return []
        racers = []
        with open(Config.RACERS_CSV, 'r') as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                racers.append({
                    'id': i,
                    'name': row.get('name', '').strip(),
                    'rank': row.get('rank', '').strip()
                })
        return racers
    
    def save_racers(self, racers):
        with open(Config.RACERS_CSV, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['name', 'rank'])
            writer.writeheader()
            for racer in racers:
                writer.writerow({
                    'name': racer['name'],
                    'rank': racer['rank']
                })
        return True
    
    def add_racer(self, name, rank=''):
        racers = self.get_racers()
        racers.append({'id': len(racers), 'name': name, 'rank': rank})
        self.save_racers(racers)
        return racers
    
    def remove_racer(self, racer_id):
        racers = self.get_racers()
        racers = [r for r in racers if r['id'] != racer_id]
        self.save_racers(racers)
        return racers
    
    def clear_all(self):
        self.save_racers([])
        return []

# ==================== TOURNAMENT STATUS ====================
class TournamentStatus:
    def get_status(self):
        status = {
            'total_racers': 0,
            'completed_heats': 0,
            'total_heats': 0,
            'current_heat': None,
            'tournament_started': False
        }
        
        if Config.STATE_JSON.exists():
            try:
                with open(Config.STATE_JSON) as f:
                    data = json.load(f)
                    status['total_racers'] = len(data.get('racers', {}))
                    matches = data.get('matches', {})
                    status['total_heats'] = len([m for m in matches.values() if m.get('heat_no')])
                    status['completed_heats'] = len([m for m in matches.values() if m.get('complete')])
                    status['tournament_started'] = True
            except:
                pass
        
        if Config.EVENTS_JSONL.exists():
            try:
                with open(Config.EVENTS_JSONL) as f:
                    lines = f.readlines()
                    for line in reversed(lines[-10:]):
                        try:
                            event = json.loads(line)
                            if 'heat' in event:
                                status['current_heat'] = event['heat']
                                break
                        except:
                            pass
            except:
                pass
        
        return status
    
    def get_schedule(self):
        if not Config.HEATS_FULL_CSV.exists():
            return []
        
        schedule = []
        with open(Config.HEATS_FULL_CSV) as f:
            reader = csv.DictReader(f)
            for row in reader:
                schedule.append({
                    'session': row.get('session', ''),
                    'heat': row.get('heat', ''),
                    'bracket': row.get('bracket', ''),
                    'round': row.get('round', ''),
                    'match_id': row.get('match_id', ''),
                    'lane1': row.get('lane1_name', 'TBD'),
                    'lane2': row.get('lane2_name', 'TBD')
                })
        return schedule

# ==================== HTTP REQUEST HANDLER ====================
class DerbyGUIHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, racer_mgr=None, proc_mgr=None, tourney_status=None, **kwargs):
        self.racer_mgr = racer_mgr
        self.proc_mgr = proc_mgr
        self.tourney_status = tourney_status
        super().__init__(*args, **kwargs)
    
    def log_message(self, format, *args):
        pass
    
    def do_GET(self):
        parsed = urlparse(self.path)
        
        try:
            if parsed.path == '/':
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                # Load HTML from external file
                html_file = Path(__file__).parent / "derby_gui.html"
                if html_file.exists():
                    with open(html_file, 'r') as f:
                        self.wfile.write(f.read().encode())
                else:
                    self.wfile.write(b"<h1>Error: derby_gui.html not found</h1>")
            
            elif parsed.path == '/api/racers':
                racers = self.racer_mgr.get_racers()
                self.send_json({'racers': racers})
            
            elif parsed.path == '/api/status':
                process_status = self.proc_mgr.get_status()
                tournament_status = self.tourney_status.get_status()
                self.send_json({
                    'process_status': process_status,
                    'tournament_status': tournament_status
                })
            
            elif parsed.path == '/api/schedule':
                schedule = self.tourney_status.get_schedule()
                self.send_json({'schedule': schedule})
            
            else:
                self.send_error(404)
        except Exception as e:
            print(f"Error in GET {parsed.path}: {e}")
            import traceback
            traceback.print_exc()
            self.send_error(500, str(e))
    
    def do_POST(self):
        parsed = urlparse(self.path)
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        
        try:
            data = json.loads(body) if body else {}
        except Exception as e:
            print(f"Error parsing POST body: {e}")
            data = {}
        
        try:
            if parsed.path == '/api/racers/add':
                name = data.get('name', '').strip()
                rank = data.get('rank', '').strip()
                print(f"Adding racer: {name}, rank: {rank}")
                if name:
                    racers = self.racer_mgr.add_racer(name, rank)
                    self.send_json({'success': True, 'racers': racers})
                else:
                    self.send_json({'success': False, 'message': 'Name required'})
            
            elif parsed.path == '/api/racers/remove':
                racer_id = data.get('id')
                print(f"Removing racer ID: {racer_id}")
                racers = self.racer_mgr.remove_racer(racer_id)
                self.send_json({'success': True, 'racers': racers})
            
            elif parsed.path == '/api/racers/clear':
                print("Clearing all racers")
                racers = self.racer_mgr.clear_all()
                self.send_json({'success': True, 'racers': racers})
            
            elif parsed.path == '/api/tournament/start':
                print("Starting tournament...")
                messages = []
                
                success, msg = self.proc_mgr.start_bracket_server()
                messages.append(msg)
                if not success:
                    self.send_json({'success': False, 'message': '\n'.join(messages)})
                    return
                time.sleep(1)
                
                success, msg = self.proc_mgr.start_tourney_manager()
                messages.append(msg)
                if not success:
                    self.send_json({'success': False, 'message': '\n'.join(messages)})
                    return
                time.sleep(2)
                
                success, msg = self.proc_mgr.start_race_listener()
                messages.append(msg)
                
                if success:
                    messages.append(f"\nWeb Bracket: http://{self.headers.get('Host', 'localhost').split(':')[0]}:{Config.WEB_PORT}/bracket_view.html")
                    self.send_json({'success': True, 'message': '\n'.join(messages)})
                else:
                    self.send_json({'success': False, 'message': '\n'.join(messages)})
            
            elif parsed.path == '/api/tournament/stop':
                print("Stopping all systems...")
                success, msg = self.proc_mgr.stop_all()
                self.send_json({'success': success, 'message': msg})
            
            else:
                self.send_error(404)
        except Exception as e:
            print(f"Error in POST {parsed.path}: {e}")
            import traceback
            traceback.print_exc()
            self.send_json({'success': False, 'message': str(e)})
    
    def send_json(self, data):
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

# ==================== MAIN SERVER ====================
def make_handler(racer_mgr, proc_mgr, tourney_status):
    def handler(*args, **kwargs):
        DerbyGUIHandler(*args, racer_mgr=racer_mgr, proc_mgr=proc_mgr, 
                       tourney_status=tourney_status, **kwargs)
    return handler

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Pinewood Derby Web GUI")
    parser.add_argument('--port', type=int, default=5000, help='GUI port (default: 5000)')
    args = parser.parse_args()
    
    Config.GUI_PORT = args.port
    
    racer_mgr = RacerManager()
    proc_mgr = ProcessManager()
    tourney_status = TournamentStatus()
    
    def signal_handler(sig, frame):
        print("\n\n🛑 Shutting down...")
        proc_mgr.stop_all()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    handler = make_handler(racer_mgr, proc_mgr, tourney_status)
    server = HTTPServer(('0.0.0.0', Config.GUI_PORT), handler)
    
    print("=" * 60)
    print("🏁 Pinewood Derby Web GUI Server")
    print("=" * 60)
    print(f"\n✓ Server running on port {Config.GUI_PORT}")
    print(f"\n📺 Access the GUI at:")
    print(f"   http://localhost:{Config.GUI_PORT}")
    
    try:
        import socket
        hostname = socket.gethostname()
        ip = socket.gethostbyname(hostname)
        print(f"   http://{ip}:{Config.GUI_PORT}")
    except:
        pass
    
    print(f"\n💡 For SSH access:")
    print(f"   ssh -L {Config.GUI_PORT}:localhost:{Config.GUI_PORT} pi@your-pi-ip")
    print(f"   Then open: http://localhost:{Config.GUI_PORT}")
    
    print(f"\n⚠️  Press Ctrl+C to stop\n")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n\n🛑 Shutting down...")
        proc_mgr.stop_all()

if __name__ == "__main__":
    main()
