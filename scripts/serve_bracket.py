#!/usr/bin/env python3
import http.server, socketserver, os, argparse

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=".", help="Directory to serve")
    ap.add_argument("--port", type=int, default=8080)
    args = ap.parse_args()
    os.chdir(args.dir)
    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("", args.port), handler) as httpd:
        print(f"Serving {os.getcwd()} on http://0.0.0.0:{args.port}")
        httpd.serve_forever()

if __name__ == "__main__":
    main()
