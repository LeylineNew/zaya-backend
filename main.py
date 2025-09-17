"""Zaya Chatbot Backend - Main Application Module.

This module implements a FastAPI-based chatbot backend service for the Leyline platform.
It provides intelligent customer service functionality by integrating OpenAI GPT models
and Feishu Bitable for conversation logging and data analytics.

Key Features:
    - RESTful API endpoint for chat interactions
    - OpenAI GPT integration for intelligent responses
    - Feishu Bitable integration for conversation logging
    - User conversation history management
    - Platform-specific content filtering
    - CORS middleware for cross-origin requests

Dependencies:
    - FastAPI: Web framework for building APIs
    - OpenAI: GPT model integration
    - Feishu: Data logging and storage
    - Pydantic: Data validation and serialization

Author: Leyline Team
Version: 1.0.0
"""

import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from openai import OpenAI
from feishu_logger import upsert_log_to_bitable
import json
from pathlib import Path
FAQ_CONTEXT = Path("faqs.txt").read_text()

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000",
                  "https://staging.leylinepro.ai",
                  "https://staging.leylinepro.ai/mktp"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

class ZayaLog(BaseModel):
    """Pydantic model for Zaya chatbot log data.
    
    This model defines the structure for incoming chat log requests,
    including user information, message content, and conversation context.
    
    Attributes:
        userId (str): Unique identifier for the user.
        userIntent (str): User's role or intent (e.g., 'creator', 'developer').
        userMessage (str): The actual message content from the user.
        timestamp (str): ISO format timestamp of when the message was sent.
        pageUrl (str): URL of the page where the chat interaction occurred.
        fullConversation (str): Complete conversation history as a JSON string.
        
    Example:
        >>> log_data = ZayaLog(
        ...     userId="user123",
        ...     userIntent="creator",
        ...     userMessage="How do I use StormEye?",
        ...     timestamp="2025-09-17T10:30:00Z",
        ...     pageUrl="https://leylinepro.ai/mktp",
        ...     fullConversation='[{"role": "user", "content": "Hello"}]'
        ... )
    """
    userId: str
    userIntent: str
    userMessage: str
    timestamp: str
    pageUrl: str
    fullConversation: str  # JSON string

# Temporary memory to track full message history for better AI replies
user_conversations = {}

@app.post("/api/zaya-log")
async def log_zaya_data(data: ZayaLog):
    """Process and log user chat interactions.
    
    This endpoint receives user chat data, generates conversation summaries,
    logs the interaction to Feishu Bitable, and returns an AI-generated response.
    
    Args:
        data (ZayaLog): The chat log data containing user information and message.
        
    Returns:
        dict: Response containing:
            - success (bool): Whether the operation was successful
            - feishu_response (dict): Response from Feishu logging operation
            - ai_response (str): AI-generated reply to the user message
            
    Raises:
        Exception: If OpenAI API calls fail, falls back to empty summary or error message.
        
    Example:
        >>> # POST /api/zaya-log
        >>> {
        ...     "userId": "user123",
        ...     "userIntent": "creator",
        ...     "userMessage": "How do I use AI Film Agent?",
        ...     "timestamp": "2025-09-17T10:30:00Z",
        ...     "pageUrl": "https://leylinepro.ai",
        ...     "fullConversation": '[{"role": "user", "content": "Hello"}]'
        ... }
        >>> # Response:
        >>> {
        ...     "success": True,
        ...     "feishu_response": {"code": 0, "msg": "success"},
        ...     "ai_response": "AI Film Agent helps you create cinematic scenes..."
        ... }
    """
    print("Received log:", data.dict())

    # Append message to plain text summary for summarization
    user_conversations.setdefault(data.userId, [])
    user_conversations[data.userId].append(data.userMessage)
    plain_text_convo = "\n".join(
        m if isinstance(m, str) else m.get("content", "")
        for m in user_conversations[data.userId]
    )


    # Summarize plain-text version of full convo
    summary_prompt = f"Summarize this user's conversation briefly:\n{plain_text_convo}"
    try:
        summary_response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{ "role": "user", "content": summary_prompt }],
            temperature=0.5,
            max_tokens=60
        )
        summary = summary_response.choices[0].message.content.strip()
    except Exception as e:
        print("OpenAI summary error:", e)
        summary = ""

    # Write to Feishu
    result = upsert_log_to_bitable(
        user_id=data.userId,
        intent=data.userIntent,
        message=data.userMessage,
        timestamp=data.timestamp,
        url=data.pageUrl,
        summary=summary,
        full_convo=data.fullConversation
    )

    # Get AI response based on full message history
    ai_reply = generate_ai_response(data.userIntent, data.userMessage, data.userId)

    return {
        "success": True,
        "feishu_response": result,
        "ai_response": ai_reply
    }

def generate_ai_response(intent, message, user_id):
    """Generate AI-powered response to user messages.
    
    This function creates contextual responses using OpenAI GPT models,
    with platform-specific filtering and conversation history management.
    
    Args:
        intent (str): User's role or intent (e.g., 'creator', 'developer').
        message (str): The user's message content.
        user_id (str): Unique identifier for the user to track conversation history.
        
    Returns:
        str: AI-generated response message. Returns platform restriction message
             if the query is not platform-related, or error message if API fails.
             
    Raises:
        Exception: If OpenAI API call fails, returns fallback error message.
        
    Example:
        >>> response = generate_ai_response(
        ...     intent="creator",
        ...     message="How do I use Thunderr Squad?",
        ...     user_id="user123"
        ... )
        >>> print(response)
        'Thunderr Squad is an AI-powered growth platform...'
        
        >>> response = generate_ai_response(
        ...     intent="creator", 
        ...     message="What's the weather like?",
        ...     user_id="user123"
        ... )
        >>> print(response)
        "I'm only authorized to answer questions on Leyline platform..."
    """
    user_conversations.setdefault(user_id, [])
    
    # Check if the message is related to our platform
    platform_keywords = [
        "leyline", "thunderr squad", "ai film agent", "stormeye", "creator", "developer",
        "tiktok", "instagram", "youtube", "reels", "shorts", "content", "video", "ai",
        "growth", "platform", "tool", "feature", "help", "support", "how to", "what is"
    ]
    
    message_lower = message.lower()
    is_platform_related = any(keyword in message_lower for keyword in platform_keywords)
    
    if not is_platform_related:
        return "I'm only authorized to answer questions on Leyline platform, Thunderr Squad, AI Film Agent, and related creator/developer tools. How can I help you with our platform?"
    
    messages = [{
        "role": "system",
        "content": f"""You are Zaya, a helpful assistant for creators and developers using Leyline.

    Use the following knowledge base to answer any platform-related questions:
    {FAQ_CONTEXT}

    Keep answers concise and friendly. Only answer questions related to our platform, tools, and services."""
    }]

    # Add prior user messages
    for m in user_conversations[user_id]:
        if isinstance(m, dict) and "role" in m:
            messages.append(m)
        elif isinstance(m, str):
            messages.append({"role": "user", "content": m})

    # Add latest message
    user_msg = {"role": "user", "content": message}
    user_conversations[user_id].append(user_msg)
    messages.append(user_msg)

    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=messages,
            temperature=0.7,
            max_tokens=150
        )
        reply = response.choices[0].message.content.strip()
        user_conversations[user_id].append({"role": "assistant", "content": reply})
        return reply
    except Exception as e:
        print("OpenAI error:", e)
        return "Sorry, something went wrong generating my reply!"
