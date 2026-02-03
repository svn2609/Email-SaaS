#!/usr/bin/env python3
"""
Test microservices with real seeded data
"""
import requests
import json
from typing import Dict, Any, Optional, List

# Configuration - Update with your actual service URLs
SERVICES = {
    "CLERK": "http://a8f9feb5371674a6eb1043098fb00bb1-813062948.us-east-1.elb.amazonaws.com:6000",
    "AURINKO": "http://a81a16d2fbbb7491e895710635997c68-152669864.us-east-1.elb.amazonaws.com:8000",
    "MAILS": "http://a14d9f155deb2442ca5613a0b05ce3c8-919369305.us-east-1.elb.amazonaws.com:9000",
    "RAG": "http://a73a67e73c7034f728aa3a92d4f90d45-1195705773.us-east-1.elb.amazonaws.com:10000",
    "ORAMA": "http://ae8998f22e5814b0aba256a874d962c6-1291147255.us-east-1.elb.amazonaws.com:53477"
}


def make_request(method: str, url: str, data: Optional[Dict] = None, params: Optional[Dict] = None) -> Dict[str, Any]:
    """Make HTTP request and return result"""
    try:
        if method == "GET":
            response = requests.get(url, params=params, timeout=10)
        elif method == "POST":
            response = requests.post(url, json=data, timeout=10)
        else:
            return {"error": f"Unsupported method: {method}"}

        result = {
            "status_code": response.status_code,
            "success": response.status_code in [200, 201],
            "url": url,
            "method": method
        }

        try:
            result["response"] = response.json()
        except:
            result["response"] = response.text[:200]

        return result

    except requests.exceptions.Timeout:
        return {"error": "Request timeout", "url": url}
    except requests.exceptions.ConnectionError:
        return {"error": "Connection error", "url": url}
    except Exception as e:
        return {"error": str(e), "url": url}


def print_result(test_name: str, result: Dict[str, Any]):
    """Pretty print test result"""
    print(f"\n{'='*70}")
    print(f"TEST: {test_name}")
    print(f"{'='*70}")

    if "error" in result:
        print(f"❌ ERROR: {result['error']}")
        if "url" in result:
            print(f"URL: {result['url']}")
    else:
        status_icon = "✅" if result['success'] else "❌"
        print(f"{status_icon} {result['method']} {result['url']}")
        print(f"Status Code: {result['status_code']}")
        print(f"Response: {json.dumps(result['response'], indent=2)}")


def get_all_users() -> List[Dict]:
    """Get all users from database"""
    print("\n" + "="*70)
    print("FETCHING ALL USERS FROM DATABASE")
    print("="*70)

    # Since there's no "get all users" endpoint, we'll try known user IDs
    user_ids = [f"user_test_{i:03d}" for i in range(1, 6)]
    users = []

    for user_id in user_ids:
        result = make_request("GET", f"{SERVICES['CLERK']}/users/{user_id}")
        if result.get('success'):
            users.append(result['response'])
            print(f"✅ Found user: {user_id}")
        else:
            print(f"⚠️  User not found: {user_id}")

    print(f"\n📊 Total users found: {len(users)}")
    return users


def test_clerk_with_real_data(users: List[Dict]):
    """Test CLERK service with real user data"""
    print("\n" + "="*70)
    print("TESTING CLERK SERVICE WITH REAL DATA")
    print("="*70)

    if not users:
        print("⚠️  No users available for testing")
        return

    # Test with first user
    user = users[0]
    result = make_request("GET", f"{SERVICES['CLERK']}/users/{user['id']}")
    print_result(f"CLERK - Get User {user['id']}", result)


def test_mails_with_real_data(users: List[Dict]):
    """Test MAILS service with real user data"""
    print("\n" + "="*70)
    print("TESTING MAILS SERVICE WITH REAL DATA")
    print("="*70)

    if not users:
        print("⚠️  No users available for testing")
        return

    user = users[0]

    # Get all accounts for user
    result = make_request("GET", f"{SERVICES['MAILS']}/account/accounts", params={"user_id": user['id']})
    print_result(f"MAILS - Get Accounts for {user['id']}", result)

    # Get email suggestions
    result = make_request("GET", f"{SERVICES['MAILS']}/account/suggestions", params={"accountId": "test_account_001"})
    print_result("MAILS - Get Email Suggestions", result)

    # Get thread count
    result = make_request("GET", f"{SERVICES['MAILS']}/account/num-threads",
                         params={"accountId": "test_account_001", "tab": "inbox"})
    print_result("MAILS - Get Thread Count", result)


def test_rag_service():
    """Test RAG AI service"""
    print("\n" + "="*70)
    print("TESTING RAG SERVICE (AI FEATURES)")
    print("="*70)

    # Test email generation
    generate_data = {
        "context": "Customer requested a refund for order #12345",
        "prompt": "Write a professional email approving the refund"
    }
    result = make_request("POST", f"{SERVICES['RAG']}/ai/mail/generateEmail", data=generate_data)
    print_result("RAG - Generate Refund Email", result)

    # Test autocomplete
    autocomplete_data = {
        "context": "I hope this email finds you well. I wanted to reach out",
        "prompt": "to discuss"
    }
    result = make_request("POST", f"{SERVICES['RAG']}/ai/mail/autocomplete", data=autocomplete_data)
    print_result("RAG - Autocomplete Email", result)


def test_all_health_checks():
    """Test health checks for all services"""
    print("\n" + "="*70)
    print("HEALTH CHECK - ALL SERVICES")
    print("="*70)

    results = []
    for service_name, base_url in SERVICES.items():
        result = make_request("GET", f"{base_url}/health")
        success = result.get('success', False)
        status = "✅ HEALTHY" if success else "❌ DOWN"
        print(f"{service_name:10} | {status}")
        results.append({"service": service_name, "healthy": success})

    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    healthy_count = sum(1 for r in results if r['healthy'])
    total_count = len(results)
    print(f"Healthy Services: {healthy_count}/{total_count}")

    return results


def comprehensive_test():
    """Run comprehensive tests with real data"""
    print("\n" + "="*70)
    print("COMPREHENSIVE TESTING WITH REAL DATA")
    print("="*70)

    # Step 1: Health checks
    test_all_health_checks()

    # Step 2: Get all users
    users = get_all_users()

    if not users:
        print("\n❌ No users found in database!")
        print("💡 Please run seed_test_data.py first to create test users")
        return

    # Step 3: Test CLERK with real data
    test_clerk_with_real_data(users)

    # Step 4: Test MAILS with real data
    test_mails_with_real_data(users)

    # Step 5: Test RAG AI features
    test_rag_service()

    print("\n" + "="*70)
    print("✅ COMPREHENSIVE TESTING COMPLETED")
    print("="*70)


def interactive_menu():
    """Interactive menu for testing"""
    while True:
        print("\n" + "="*70)
        print("EMAIL SAAS MICROSERVICES - TESTING MENU")
        print("="*70)
        print("\n1. Quick health check (all services)")
        print("2. Comprehensive test with real data")
        print("3. Test CLERK service")
        print("4. Test MAILS service")
        print("5. Test RAG AI service")
        print("6. Get all users")
        print("7. Exit")

        choice = input("\nEnter choice (1-7): ").strip()

        if choice == "1":
            test_all_health_checks()
        elif choice == "2":
            comprehensive_test()
        elif choice == "3":
            users = get_all_users()
            test_clerk_with_real_data(users)
        elif choice == "4":
            users = get_all_users()
            test_mails_with_real_data(users)
        elif choice == "5":
            test_rag_service()
        elif choice == "6":
            get_all_users()
        elif choice == "7":
            print("\nExiting...")
            break
        else:
            print("\n❌ Invalid choice. Please try again.")


if __name__ == "__main__":
    interactive_menu()
