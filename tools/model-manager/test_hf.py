import requests

def test_hf():
    # 1. No token, no query
    resp1 = requests.get("https://huggingface.co/api/models", params={"limit": 5, "sort": "downloads", "direction": -1})
    print("No token:", len(resp1.json()))

    # 2. Add an invalid token just to see if it causes empty response or 401
    # We can't easily test with user's token. Let's just test with a dummy token.
    resp2 = requests.get("https://huggingface.co/api/models", params={"limit": 5, "sort": "downloads", "direction": -1}, headers={"Authorization": "Bearer hf_dummy"})
    try:
        print("Dummy token:", len(resp2.json()))
    except requests.JSONDecodeError:
        print("Dummy token error:", resp2.status_code)

test_hf()
