"""Feishu Bitable Integration Module.

This module handles authentication and data operations with Feishu (Lark) Bitable,
providing functionality to log user conversations and interactions for analytics
and customer service purposes.

Key Features:
    - Feishu tenant access token management
    - Bitable record creation and updates (upsert operations)
    - Conversation data formatting and storage
    - Error handling for API failures

Dependencies:
    - requests: HTTP client for Feishu API calls
    - python-dateutil: Date/time parsing utilities
    - python-dotenv: Environment variable management

Environment Variables:
    FEISHU_APP_ID: Feishu application ID
    FEISHU_APP_SECRET: Feishu application secret
    FEISHU_TABLE_APP_TOKEN: Bitable application token
    FEISHU_TABLE_ID: Target table ID in Bitable

Author: Leyline Team
Version: 1.0.0
"""

import os
import requests
import json
from datetime import datetime
from dateutil import parser
from dotenv import load_dotenv

load_dotenv()

APP_ID = os.getenv("FEISHU_APP_ID")
APP_SECRET = os.getenv("FEISHU_APP_SECRET")
BTABLE_APP_TOKEN = os.getenv("FEISHU_TABLE_APP_TOKEN")
BTABLE_TABLE_ID = os.getenv("FEISHU_TABLE_ID")

def get_tenant_access_token():
    """Retrieve Feishu tenant access token for API authentication.
    
    This function authenticates with Feishu using app credentials and returns
    a tenant access token required for subsequent API calls.
    
    Returns:
        str: Feishu tenant access token for API authentication.
        
    Raises:
        ValueError: If authentication fails due to invalid credentials or API error.
        
    Example:
        >>> token = get_tenant_access_token()
        >>> print(f"Token: {token[:10]}...")
        Token: t-g1044d...
        
    Note:
        Requires FEISHU_APP_ID and FEISHU_APP_SECRET environment variables.
    """
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    headers = { "Content-Type": "application/json" }
    data = { "app_id": APP_ID, "app_secret": APP_SECRET }

    response = requests.post(url, json=data, headers=headers)
    res_json = response.json()
    if "tenant_access_token" in res_json:
        return res_json["tenant_access_token"]
    else:
        print("Failed to get tenant access token:", res_json)
        raise ValueError("Failed to get tenant access token. Check app credentials and .env setup.")

def upsert_log_to_bitable(user_id, intent, message, timestamp, url, summary, full_convo):
    """Insert or update user conversation log in Feishu Bitable.
    
    This function performs an upsert operation (insert or update) for user conversation
    records in Feishu Bitable. If a record exists for the user, it updates the existing
    record; otherwise, it creates a new one.
    
    Args:
        user_id (str): Unique identifier for the user.
        intent (str): User's role or intent (e.g., 'creator', 'developer').
        message (str): The latest message from the user.
        timestamp (str): ISO format timestamp of the message.
        url (str): URL of the page where the interaction occurred.
        summary (str): AI-generated summary of the conversation.
        full_convo (str): Complete conversation history as JSON string.
        
    Returns:
        dict: Response from Feishu API containing operation result and metadata.
        
    Raises:
        ValueError: If authentication fails (propagated from get_tenant_access_token).
        requests.exceptions.RequestException: If HTTP requests to Feishu API fail.
        json.JSONDecodeError: If full_convo is not valid JSON.
        
    Example:
        >>> result = upsert_log_to_bitable(
        ...     user_id="user123",
        ...     intent="creator",
        ...     message="How do I use AI Film Agent?",
        ...     timestamp="2025-09-17T10:30:00Z",
        ...     url="https://leylinepro.ai",
        ...     summary="User asking about AI Film Agent usage",
        ...     full_convo='[{"role": "user", "content": "Hello"}]'
        ... )
        >>> print(result.get("code"))
        0
        
    Note:
        Requires FEISHU_TABLE_APP_TOKEN and FEISHU_TABLE_ID environment variables.
        The function automatically formats the conversation JSON for better readability.
    """
    token = get_tenant_access_token()
    base_url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{BTABLE_APP_TOKEN}/tables/{BTABLE_TABLE_ID}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    query_url = f"{base_url}/records?filter=CurrentValue.[User ID]=\"{user_id}\""
    res = requests.get(query_url, headers=headers)
    records = res.json().get("data", {}).get("items", [])

    formatted_full_convo = json.dumps(json.loads(full_convo), indent=2, ensure_ascii=False)

    payload = {
        "fields": {
            "User ID": user_id,
            "User Intent": intent,
            "Last Message": message,
            "Timestamp": int(parser.isoparse(timestamp).timestamp()) * 1000,
            "Page URL": url,
            "Full Conversation": formatted_full_convo,
            "Conversation Summary": summary
        }
    }

    if records:
        record_id = records[0]["record_id"]
        update_url = f"{base_url}/records/{record_id}"
        response = requests.put(update_url, headers=headers, json=payload)
    else:
        create_url = f"{base_url}/records"
        response = requests.post(create_url, headers=headers, json=payload)

    print("Feishu payload:", json.dumps(payload, indent=2, ensure_ascii=False))
    print("Feishu response:", response.json())
    return response.json()
