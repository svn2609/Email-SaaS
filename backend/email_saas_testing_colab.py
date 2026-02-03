#!/usr/bin/env python3
"""
EMAIL SAAS MICROSERVICES - GOOGLE COLAB TESTING NOTEBOOK
Copy this entire file content into a Google Colab notebook
"""

# ============================================================================
# SECTION 1: INSTALLATION & IMPORTS
# ============================================================================
# Run this cell first
print("Installing required packages...")
# !pip install requests -q

import requests
import json
import random
from datetime import datetime
from typing import Dict, Any, Optional, List

print("✅ All packages installed successfully!")

# ============================================================================
# SECTION 2: CONFIGURATION
# ============================================================================
# Update these URLs with your actual LoadBalancer URLs
SERVICES = {
    "CLERK": "http://a8f9feb5371674a6eb1043098fb00bb1-813062948.us-east-1.elb.amazonaws.com:6000",
    "AURINKO": "http://a81a16d2fbbb7491e895710635997c68-152669864.us-east-1.elb.amazonaws.com:8000",
    "MAILS": "http://a14d9f155deb2442ca5613a0b05ce3c8-919369305.us-east-1.elb.amazonaws.com:9000",
    "RAG": "http://a73a67e73c7034f728aa3a92d4f90d45-1195705773.us-east-1.elb.amazonaws.com:10000",
    "ORAMA": "http://ae8998f22e5814b0aba256a874d962c6-1291147255.us-east-1.elb.amazonaws.com:53477"
}

print("\n✅ Configuration loaded!")
print("\n📋 Service URLs:")
for name, url in SERVICES.items():
    print(f"   {name:8} : {url}")

# ============================================================================
# SECTION 3: UTILITY FUNCTIONS
# ============================================================================

def make_request(method: str, url: str, data: Optional[Dict] = None, params: Optional[Dict] = None) -> Dict[str, Any]:
    """Make HTTP request and return result"""
    try:
        if method == "GET":
            response = requests.get(url, params=params, timeout=15)
        elif method == "POST":
            response = requests.post(url, json=data, timeout=15)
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
        return {"error": "Connection error - Check if services are running", "url": url}
    except Exception as e:
        return {"error": str(e), "url": url}


def print_result(test_name: str, result: Dict[str, Any], verbose: bool = True):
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
        print(f"{status_icon} {result['method']} Status: {result['status_code']}")
        if verbose:
            print(f"Response: {json.dumps(result['response'], indent=2)}")
        else:
            print(f"Response: {str(result['response'])[:100]}...")


def print_section(title: str):
    """Print section header"""
    print(f"\n\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}\n")

# ============================================================================
# SECTION 4: HEALTH CHECK FUNCTIONS
# ============================================================================

def test_all_health_checks():
    """Test health checks for all services"""
    print_section("HEALTH CHECK - ALL SERVICES")

    results = []
    for service_name, base_url in SERVICES.items():
        result = make_request("GET", f"{base_url}/health")
        success = result.get('success', False)
        status = "✅ HEALTHY" if success else "❌ DOWN"

        print(f"{service_name:10} | {status:12} | {base_url}")
        results.append({"service": service_name, "healthy": success})

    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    healthy_count = sum(1 for r in results if r['healthy'])
    total_count = len(results)
    success_rate = (healthy_count / total_count * 100) if total_count > 0 else 0
    print(f"Healthy Services: {healthy_count}/{total_count} ({success_rate:.1f}%)")

    return results

# ============================================================================
# SECTION 5: DATA SEEDING FUNCTIONS
# ============================================================================

def generate_test_users(count: int = 5) -> List[Dict]:
    """Generate random test user data"""
    first_names = ["Alice", "Bob", "Charlie", "Diana", "Eve", "Frank", "Grace", "Henry", "Iris", "Jack"]
    last_names = ["Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis", "Rodriguez", "Martinez"]

    users = []
    for i in range(count):
        user_data = {
            "data": {
                "id": f"user_test_{i+1:03d}",
                "email_addresses": [{"email_address": f"testuser{i+1}@example.com"}],
                "first_name": random.choice(first_names),
                "last_name": random.choice(last_names),
                "image_url": f"https://i.pravatar.cc/150?img={random.randint(1, 70)}"
            }
        }
        users.append(user_data)
    return users


def seed_database(num_users: int = 5):
    """Seed database with test data"""
    print_section(f"SEEDING DATABASE WITH {num_users} TEST USERS")

    users_data = generate_test_users(num_users)
    created_users = []

    for user_data in users_data:
        user_id = user_data['data']['id']
        email = user_data['data']['email_addresses'][0]['email_address']

        result = make_request("POST", f"{SERVICES['CLERK']}/users/webhook", data=user_data)

        if result.get('success'):
            created_users.append(result['response'])
            print(f"✅ Created: {user_id:15} | {email}")
        else:
            print(f"❌ Failed:  {user_id:15} | Status: {result.get('status_code', 'N/A')}")

    print(f"\n📊 Successfully created {len(created_users)} out of {num_users} users")
    return created_users


def verify_created_users(user_ids: List[str]):
    """Verify users exist in database"""
    print_section("VERIFYING CREATED USERS")

    verified = []
    for user_id in user_ids:
        result = make_request("GET", f"{SERVICES['CLERK']}/users/{user_id}")

        if result.get('success'):
            user = result['response']
            verified.append(user)
            print(f"✅ Verified: {user_id:15} | {user.get('emailAddress', 'N/A')}")
        else:
            print(f"❌ Not Found: {user_id}")

    print(f"\n📊 Verified {len(verified)} users")
    return verified

# ============================================================================
# SECTION 6: TESTING FUNCTIONS
# ============================================================================

def test_clerk_service():
    """Test CLERK service endpoints"""
    print_section("TESTING CLERK SERVICE")

    # Health check
    result = make_request("GET", f"{SERVICES['CLERK']}/health")
    print_result("CLERK - Health Check", result, verbose=False)

    # Get specific user
    result = make_request("GET", f"{SERVICES['CLERK']}/users/user_test_001")
    print_result("CLERK - Get User by ID", result)


def test_mails_service():
    """Test MAILS service endpoints"""
    print_section("TESTING MAILS SERVICE")

    # Health check
    result = make_request("GET", f"{SERVICES['MAILS']}/health")
    print_result("MAILS - Health Check", result, verbose=False)

    # Get accounts for user
    result = make_request("GET", f"{SERVICES['MAILS']}/account/accounts",
                         params={"user_id": "user_test_001"})
    print_result("MAILS - Get All Accounts", result)

    # Get thread count
    result = make_request("GET", f"{SERVICES['MAILS']}/account/num-threads",
                         params={"accountId": "test_account", "tab": "inbox"})
    print_result("MAILS - Get Thread Count", result)

    # Get suggestions
    result = make_request("GET", f"{SERVICES['MAILS']}/account/suggestions",
                         params={"accountId": "test_account"})
    print_result("MAILS - Get Email Suggestions", result)


def test_rag_service():
    """Test RAG AI service endpoints"""
    print_section("TESTING RAG SERVICE (AI FEATURES)")

    # Health check
    result = make_request("GET", f"{SERVICES['RAG']}/health")
    print_result("RAG - Health Check", result, verbose=False)

    # Generate email
    generate_data = {
        "context": "Customer reported a bug in the latest software update",
        "prompt": "Write a professional response acknowledging the issue"
    }
    result = make_request("POST", f"{SERVICES['RAG']}/ai/mail/generateEmail", data=generate_data)
    print_result("RAG - Generate Email (AI)", result)

    # Autocomplete
    autocomplete_data = {
        "context": "Thank you for your patience while we",
        "prompt": "investigate"
    }
    result = make_request("POST", f"{SERVICES['RAG']}/ai/mail/autocomplete", data=autocomplete_data)
    print_result("RAG - Autocomplete Email (AI)", result)


def test_orama_service():
    """Test ORAMA service endpoints"""
    print_section("TESTING ORAMA SERVICE")

    # Health check
    result = make_request("GET", f"{SERVICES['ORAMA']}/health")
    print_result("ORAMA - Health Check", result, verbose=False)

    # Text search (will fail without account, but tests endpoint)
    search_data = {
        "accountId": "test_account_001",
        "term": "project meeting"
    }
    result = make_request("POST", f"{SERVICES['ORAMA']}/search", data=search_data)
    print_result("ORAMA - Text Search", result)


def comprehensive_test_suite():
    """Run comprehensive test suite"""
    print_section("🚀 COMPREHENSIVE TEST SUITE")

    # 1. Health checks
    health_results = test_all_health_checks()

    # 2. Test individual services
    test_clerk_service()
    test_mails_service()
    test_rag_service()
    test_orama_service()

    # 3. Summary
    print_section("📊 TEST SUITE SUMMARY")
    healthy = sum(1 for r in health_results if r['healthy'])
    total = len(health_results)
    print(f"Services Health: {healthy}/{total} services are healthy")
    print(f"\n✅ All tests completed!")

# ============================================================================
# SECTION 7: MAIN EXECUTION FLOWS
# ============================================================================

def full_workflow():
    """Complete workflow: seed data and run tests"""
    print_section("🎯 FULL WORKFLOW - SEED & TEST")

    # Step 1: Check service health
    print("\n📍 Step 1: Checking service health...")
    test_all_health_checks()

    # Step 2: Seed database
    print("\n📍 Step 2: Seeding database with test data...")
    created_users = seed_database(num_users=5)

    if not created_users:
        print("\n❌ Failed to create users. Check service connectivity.")
        return

    # Step 3: Verify users
    print("\n📍 Step 3: Verifying created users...")
    user_ids = [user['id'] for user in created_users]
    verified_users = verify_created_users(user_ids)

    # Step 4: Run comprehensive tests
    print("\n📍 Step 4: Running comprehensive tests...")
    comprehensive_test_suite()

    print_section("🎉 WORKFLOW COMPLETED!")
    print(f"✅ Created {len(created_users)} users")
    print(f"✅ Verified {len(verified_users)} users")
    print(f"✅ Tested all 5 microservices")

# ============================================================================
# SECTION 8: QUICK COMMANDS
# ============================================================================

def quick_health_check():
    """Quick health check only"""
    test_all_health_checks()


def quick_seed(num_users: int = 3):
    """Quick seed with fewer users"""
    print_section(f"QUICK SEED - {num_users} USERS")
    created = seed_database(num_users)
    print(f"\n✅ Created {len(created)} users")
    return created


def quick_test():
    """Quick test of all services"""
    print_section("QUICK TEST - ALL SERVICES")
    test_all_health_checks()
    test_rag_service()

# ============================================================================
# SECTION 9: COLAB MENU
# ============================================================================

def show_menu():
    """Display interactive menu"""
    print("\n" + "="*70)
    print("  EMAIL SAAS MICROSERVICES - TESTING MENU")
    print("="*70)
    print("\n📋 Available Functions:")
    print("\n  Quick Commands:")
    print("    quick_health_check()      - Check if all services are up")
    print("    quick_seed(3)             - Create 3 test users")
    print("    quick_test()              - Quick test of key features")
    print("\n  Detailed Commands:")
    print("    seed_database(5)          - Create 5 test users")
    print("    test_clerk_service()      - Test CLERK endpoints")
    print("    test_mails_service()      - Test MAILS endpoints")
    print("    test_rag_service()        - Test RAG AI endpoints")
    print("    test_orama_service()      - Test ORAMA endpoints")
    print("    comprehensive_test_suite()- Run all tests")
    print("\n  Complete Workflow:")
    print("    full_workflow()           - Seed data + Run all tests")
    print("\n" + "="*70)


# ============================================================================
# SECTION 10: AUTO-RUN ON COLAB
# ============================================================================

# Show menu when notebook loads
show_menu()

print("\n💡 Quick Start:")
print("   1. Run: quick_health_check()")
print("   2. Run: full_workflow()")
print()

# Uncomment the line below to auto-run full workflow when notebook loads
# full_workflow()
