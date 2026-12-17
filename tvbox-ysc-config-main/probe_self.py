import sys, json
sys.path.insert(0, r"M:\DoubaoDownloads\tvbox-agg\tvbox-ysc-config\scripts")
import urllib3
urllib3.disable_warnings()
from update import probe_self_sites
sites = probe_self_sites()
print("---返回---")
print(json.dumps(sites, ensure_ascii=False, indent=2))
