import requests
import time

base_url = "http://127.0.0.1:5000"

def test_route(url, method='GET', data=None, expected_status=200):
    try:
        if method == 'GET':
            response = requests.get(url)
        elif method == 'POST':
            response = requests.post(url, data=data)
        else:
            print(f"Unsupported method: {method}")
            return False

        if response.status_code == expected_status:
            print(f"✓ {method} {url} - Status: {response.status_code}")
            return True
        else:
            print(f"✗ {method} {url} - Status: {response.status_code} (expected {expected_status})")
            return False
    except Exception as e:
        print(f"✗ {method} {url} - Error: {e}")
        return False

# Wait for app to start
time.sleep(2)

# Test routes
tests = [
    ("/login", "GET", None, 200),
    ("/register", "GET", None, 200),
    ("/forgot_password", "GET", None, 200),
    ("/reset_password/test", "GET", None, 200),
    ("/", "GET", None, 302),  # Should redirect to login
    ("/categories", "GET", None, 302),  # Should redirect to login
    ("/subcategories", "GET", None, 302),  # Should redirect to login
    ("/add", "GET", None, 302),  # Should redirect to login
    ("/export", "GET", None, 302),  # Should redirect to login
    ("/export_excel", "GET", None, 302),  # Should redirect to login
]

passed = 0
total = len(tests)

for url, method, data, expected in tests:
    if test_route(base_url + url, method, data, expected):
        passed += 1

print(f"\nTest Results: {passed}/{total} passed")

# Test login process (simplified)
print("\nTesting login process...")
# This would require session handling, which is complex with requests
print("Manual testing required for authenticated routes")
