#!/usr/bin/env python3
import json
import sys

request = json.load(sys.stdin)
payload = request["payload"]
if payload.get("allow"):
    print(json.dumps({"action": "allow"}))
else:
    print(json.dumps({"action": "skip", "reason": "payload.allow is false"}))
