import argparse
import sys
import time
import requests

def poll_health(url: str, retries: int):
    for attempt in range(1, retries + 1):
        try:
            print(f"[Attempt {attempt}/{retries}] Polling {url}...")
            response = requests.get(url, timeout=5)

            if response.status_code == 200:
                print(f"Success! {url} returned HTTP 200.")
                sys.exit(0)
            else:
                print(f"Warning: Received non-200 status code: {response.status_code}")

        except requests.exceptions.RequestException as e:
            print(f"Request failed: {e}")

        # Wait 2 seconds before retrying, unless this was the final attempt
        if attempt < retries:
            print("Waiting 2 seconds before next retry...")
            time.sleep(2)

    print(f"Error: Health check failed for {url} after {retries} attempts.")
    sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Poll an API health endpoint with retries.")
    parser.add_argument("--url", required=True, help="Target URL to poll")
    parser.add_argument("--retries", type=int, default=3, help="Number of retry attempts (default: 3)")
    
    args = parser.parse_args()
    poll_health(args.url, args.retries)

