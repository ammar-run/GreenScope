import urllib.request
import re

url = "https://www.youtube.com/results?search_query=4k+smart+agriculture+drone+farming"
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
html = urllib.request.urlopen(req).read().decode('utf-8')

video_ids = re.findall(r"watch\?v=(\S{11})", html)
if video_ids:
    print(f"FOUND_ID={video_ids[0]}")
else:
    print("NO_ID_FOUND")
