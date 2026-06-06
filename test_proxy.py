import requests
proxy_url = "socks5h://8078661-f5b16fd7:3d5d6af8-global-219573196-5m@gate.kookeey.info:1000"
proxies = {"http": proxy_url, "https": proxy_url}
try:
    r = requests.get("https://api.ipify.org?format=json", proxies=proxies, timeout=10)
    print("OK:", r.status_code, r.text)
except Exception as e:
    print("FAIL:", type(e).__name__, str(e)[:300])
