"""
Chatbot QA Automation Script
=============================
Automated quality assurance tool for testing a conversational AI / chatbot API.

For each conversation column the script opens a single chat session and sends its
questions in order, so the chatbot's context carries across turns. This is what
makes it possible to test context-dependent behaviour such as entity switching
and topic switching (e.g. "show me brand A", then "now do the same for brand B").

For every question it records three things:
  - the chatbot's answer (HTML stripped),
  - the API's underlying `context` payload (the data the bot actually used),
  - a match verdict against the expected answer (yes / no / no data).

Usage:
    1. Copy .env.example to .env and fill in your credentials.
    2. Place your test CSV in the project root (or set INPUT_CSV env var).
    3. Run: python chatbot_qa.py

Author: Buğra
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Any

import pandas as pd
import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


API_AUTH_URL = os.environ.get("API_AUTH_URL", "https://your-api-domain.com/auth/login")
API_CHATBOT_URL = os.environ.get("API_CHATBOT_URL", "https://your-chatbot-domain.com/ask")
API_EMAIL = os.environ.get("API_EMAIL", "your-email@example.com")
API_PASSWORD = os.environ.get("API_PASSWORD", "your-password")

INPUT_CSV = os.environ.get("INPUT_CSV", "test_cases.csv")
OUTPUT_CSV = os.environ.get("OUTPUT_CSV", "test_results.csv")

ERROR_RESPONSES = ("SERVER_ERROR", "TIMEOUT", "HTTP_ERROR", "REQUEST_ERROR")

# In the input CSV each conversation block has 3 columns: Question, Expected Answer, Answer.
# The script inserts an "Expected Context" and a "Same?" column into each block, making every block 5 columns wide in the output.
INPUT_COLS_PER_CONV = 3
OUTPUT_COLS_PER_CONV = 5


def get_auth_token() -> str | None:
    """Authenticates user credentials and returns the bearer access token."""
    account = {"email": API_EMAIL, "password": API_PASSWORD}
    try:
        response = requests.post(API_AUTH_URL, json=account, timeout=15)
        response.raise_for_status()
        return response.json().get("access_token")
    except Exception as e:
        print(f"[ERROR] Authentication failed: {e}")
        return None


def ask_chatbot(token: str, message: str, session_id: str) -> tuple[Any, str | None]:
    """Sends a multi-turn chat request to the API and returns the context and response."""
    payload = {
        "message": message,
        "session_id": session_id,
        "user_token": token,
        "reset_session": False,
        "stream": False,
        "is_test": False,
    }

    try:
        response = requests.post(API_CHATBOT_URL, json=payload, timeout=60)

        if response.status_code >= 500:
            return None, "SERVER_ERROR"

        response.raise_for_status()
        full_data = response.json()

        return full_data.get("context"), full_data.get("response")

    except requests.exceptions.Timeout:
        return None, "TIMEOUT"
    except requests.exceptions.HTTPError:
        return None, "HTTP_ERROR"
    except requests.exceptions.RequestException:
        return None, "REQUEST_ERROR"


def clean_html(raw_html: str | None) -> str:
    """Strips all HTML tags from a string, returning plain text."""
    if not raw_html:
        return ""
    return re.sub(r'<[^>]*>', '', raw_html)


def classify(expected: str, actual: str) -> str:
    """Compares an expected answer against the chatbot's actual answer."""
    expected_norm = expected.strip().lower()
    if expected_norm == "no data":
        return "no data"
    if expected_norm in actual.lower():
        return "yes"
    return "no"


def build_conversation_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Inserts QA result columns dynamically and maps their indices."""
    if "Expected Context (Conv 1)" not in df.columns:
        num_convs = (len(df.columns) - 1) // INPUT_COLS_PER_CONV
        # Insert from the last block backwards so earlier indices stay valid.
        for c in range(num_convs, 0, -1):
            base = 1 + (c - 1) * INPUT_COLS_PER_CONV
            df.insert(base + 2, f"Expected Context (Conv {c})", "")
            df.insert(base + 4, f"Same? (Conv {c})", "")
    else:
        num_convs = (len(df.columns) - 1) // OUTPUT_COLS_PER_CONV

    conv_maps = []
    for c in range(1, num_convs + 1):
        q = 1 + (c - 1) * OUTPUT_COLS_PER_CONV
        conv_maps.append({
            "q": q,
            "exp": q + 1,
            "ctx": q + 2,
            "ans": q + 3,
            "same": q + 4,
            "label": f"Conversation {c}",
        })


    for conv in conv_maps:
        for key in ("ctx", "ans", "same"):
            col = df.columns[conv[key]]
            df[col] = df[col].astype(object)

    return df, conv_maps


def is_data_row(first_cell: Any) -> bool:
    """Filters out empty rows or notes by checking for a numeric row ID."""
    return str(first_cell).strip().isdigit()



def main() -> None:
    """Main function to run the QA automation."""
    token = get_auth_token()
    if not token:
        print("[FATAL] Could not obtain auth token. Exiting.")
        sys.exit(1)

    base_path = os.path.dirname(os.path.abspath(__file__))
    input_file = os.path.join(base_path, INPUT_CSV)
    output_file = os.path.join(base_path, OUTPUT_CSV)

    if not os.path.exists(input_file):
        print(f"[ERROR] Input file not found: {input_file}")
        sys.exit(1)


    df = pd.read_csv(input_file, sep=None, engine='python')
    df, conv_maps = build_conversation_columns(df)
    print(f"[INFO] Loaded {len(df)} rows, {len(conv_maps)} conversation block(s) from {INPUT_CSV}")

    stats = {"total": 0, "yes": 0, "no": 0, "no data": 0, "errors": 0}

    print("[START] QA automation is running...\n")

    # Outer loop: each conversation column gets its own persistent session.
    for conv in conv_maps:
        session_id = f"qa_{conv['label'].replace(' ', '_')}_{int(time.time())}"
        print(f"[SESSION] {conv['label']} (session ...{session_id[-6:]})")

        # Inner loop: questions in this column share the session, so context carries across turns.
        for index, row in df.iterrows():
            if not is_data_row(row.iloc[0]):
                continue

            question = row.iloc[conv["q"]]
            expected = str(row.iloc[conv["exp"]]).strip()

            if pd.isna(question) or str(question).strip().lower() in ("", "nan"):
                continue

            stats["total"] += 1
            print(f"  [{index}] {str(question)[:60]}...")

            ctx, resp = ask_chatbot(token, question, session_id)

            if resp in ERROR_RESPONSES:
                print(f"       [WARN] {resp} - skipping.")
                stats["errors"] += 1
                continue

            if resp:
                clean_resp = clean_html(resp)
                df.iloc[index, conv["ans"]] = clean_resp
                df.iloc[index, conv["ctx"]] = json.dumps(ctx)

                verdict = classify(expected, clean_resp)
                df.iloc[index, conv["same"]] = verdict
                stats[verdict] += 1
                print(f"       [{verdict.upper()}]")


    df.columns = ["" if "Unnamed" in str(col) else col for col in df.columns]

    df.to_csv(output_file, index=False, encoding='utf-8-sig')

    # Summary report
    decided = stats["yes"] + stats["no"]
    accuracy = (stats["yes"] / decided * 100) if decided else 0
    print("\n" + "=" * 50)
    print("  QA AUTOMATION REPORT")
    print("=" * 50)
    print(f"  Total questions tested : {stats['total']}")
    print(f"  Matches (yes)          : {stats['yes']}")
    print(f"  Mismatches (no)        : {stats['no']}")
    print(f"  No data                : {stats['no data']}")
    print(f"  Errors (skipped)       : {stats['errors']}")
    print(f"  Accuracy               : {accuracy:.1f}%")
    print("=" * 50)
    print(f"  Results saved to: {output_file}")


if __name__ == "__main__":
    main()
