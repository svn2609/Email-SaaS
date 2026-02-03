#!/usr/bin/env python3
"""
Seed test data into the database for testing microservices
"""
import requests
import random
import json
from datetime import datetime, timedelta

# Configuration - Update with your actual service URLs
CLERK_URL = "http://a8f9feb5371674a6eb1043098fb00bb1-813062948.us-east-1.elb.amazonaws.com:6000"
AURINKO_URL = "http://a81a16d2fbbb7491e895710635997c68-152669864.us-east-1.elb.amazonaws.com:8000"
MAILS_URL = "http://a14d9f155deb2442ca5613a0b05ce3c8-919369305.us-east-1.elb.amazonaws.com:9000"
ORAMA_URL = "http://ae8998f22e5814b0aba256a874d962c6-1291147255.us-east-1.elb.amazonaws.com:53477"

# Test data generators
def generate_users(count=5):
    """Generate random users"""
    users = []
    for i in range(count):
        user_data = {
            "data": {
                "id": f"user_test_{i+1:03d}",
                "email_addresses": [{"email_address": f"testuser{i+1}@example.com"}],
                "first_name": random.choice(["John", "Jane", "Alice", "Bob", "Charlie", "Diana", "Eve", "Frank"]),
                "last_name": random.choice(["Doe", "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller"]),
                "image_url": f"https://i.pravatar.cc/150?img={i+1}"
            }
        }
        users.append(user_data)
    return users


def create_users():
    """Create users via CLERK webhook"""
    print("\n" + "="*70)
    print("CREATING TEST USERS")
    print("="*70)

    users = generate_users(5)
    created_users = []

    for user_data in users:
        try:
            response = requests.post(f"{CLERK_URL}/users/webhook", json=user_data, timeout=10)
            if response.status_code in [200, 201]:
                user = response.json()
                created_users.append(user)
                print(f"✅ Created user: {user['id']} | {user['emailAddress']}")
            else:
                print(f"❌ Failed to create user: {response.status_code} - {response.text[:100]}")
        except Exception as e:
            print(f"❌ Error creating user: {e}")

    print(f"\n📊 Total users created: {len(created_users)}")
    return created_users


def verify_users(created_users):
    """Verify created users"""
    print("\n" + "="*70)
    print("VERIFYING CREATED USERS")
    print("="*70)

    for user in created_users:
        try:
            response = requests.get(f"{CLERK_URL}/users/{user['id']}", timeout=10)
            if response.status_code == 200:
                verified_user = response.json()
                print(f"✅ Verified user: {verified_user['id']} | {verified_user['emailAddress']}")
            else:
                print(f"❌ Failed to verify user {user['id']}: {response.status_code}")
        except Exception as e:
            print(f"❌ Error verifying user {user['id']}: {e}")


def create_accounts_directly():
    """
    NOTE: This is a direct database insert simulation
    In production, accounts are created via Aurinko OAuth flow
    For testing, we'll use the CLERK service to create test accounts
    """
    print("\n" + "="*70)
    print("NOTE: Account Creation")
    print("="*70)
    print("⚠️  Accounts are normally created via Aurinko OAuth flow")
    print("⚠️  For full testing, you need to:")
    print("   1. Set up Aurinko OAuth integration")
    print("   2. Link real email accounts")
    print("   3. Run initial email sync")
    print("\n📝 For now, we'll test with user data only")


def get_all_accounts(user_id):
    """Get all accounts for a user"""
    try:
        response = requests.get(f"{MAILS_URL}/account/accounts", params={"user_id": user_id}, timeout=10)
        if response.status_code == 200:
            accounts = response.json()
            return accounts
        return []
    except Exception as e:
        print(f"❌ Error getting accounts: {e}")
        return []


def display_summary(created_users):
    """Display summary of created data"""
    print("\n" + "="*70)
    print("DATA SEEDING SUMMARY")
    print("="*70)
    print(f"✅ Users created: {len(created_users)}")
    print("\n📋 Created Users:")
    for user in created_users:
        print(f"   - ID: {user['id']}")
        print(f"     Email: {user['emailAddress']}")
        print(f"     Name: {user['firstName']} {user['lastName']}")
        print()

    print("\n🔗 Service URLs:")
    print(f"   CLERK:   {CLERK_URL}")
    print(f"   AURINKO: {AURINKO_URL}")
    print(f"   MAILS:   {MAILS_URL}")
    print(f"   ORAMA:   {ORAMA_URL}")


def main():
    """Main seeding function"""
    print("\n" + "="*70)
    print("EMAIL SAAS - DATABASE SEEDING SCRIPT")
    print("="*70)

    # Step 1: Create users
    created_users = create_users()

    if not created_users:
        print("\n❌ No users were created. Please check your service URLs and try again.")
        return

    # Step 2: Verify users
    verify_users(created_users)

    # Step 3: Note about accounts
    create_accounts_directly()

    # Step 4: Display summary
    display_summary(created_users)

    print("\n" + "="*70)
    print("✅ SEEDING COMPLETED!")
    print("="*70)
    print("\n💡 Next steps:")
    print("   1. Run the test script to verify all endpoints")
    print("   2. Set up Aurinko OAuth to create real email accounts")
    print("   3. Run initial email sync to populate emails")
    print()


if __name__ == "__main__":
    main()
