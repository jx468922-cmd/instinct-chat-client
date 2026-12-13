#!/usr/bin/env python3
# © 2026 @x_eert (Telegram: https://t.me/x_eert) — جميع الحقوق محفوظة
# Instinct chat - clean open chat, requests only
# أوامر: /img مسار_الصورة  |  /exit للخروج
import base64
import hashlib
import json
import mimetypes
import os
import time
import uuid

import requests

API = "https://api.instinct.com/-/api/graphql"
TOKEN = "PUT_YOUR_TOKEN_HERE"  # <-- حط التوكن بتاعك هنا


def gql(query, variables=None, token=None):
    headers = {"Content-Type": "application/json", "X-Instinct-Client": "android",
               "X-Instinct-App-Version": "0.6.8", "X-Instinct-App-Build": "35",
               "User-Agent": "okhttp/4.12.0"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        r = requests.post(API, json={"query": query, "variables": variables or {}},
                          headers=headers, timeout=60)
        data = r.json()
    except Exception:
        return None
    if data.get("errors"):
        print("خطأ:", data["errors"][0].get("message"))
        return None
    return data.get("data")


SESSION_Q = "query useAuthSessionQuery { authSession { user { id name } } }"
GET_OR_CREATE = """
mutation useAgentChatGetOrCreateMutation {
  getOrCreatePersistentChat(source: APP) { id title status }
}
"""
SEND = """
mutation useAgentChatSendPersistentChatMessageMutation($input: SendPersistentChatMessageInput!) {
  sendPersistentChatMessage(input: $input) { chatId wakeId }
}
"""
HISTORY = """
query useChatHistoryQuery($chatId: ID!, $limit: Int) {
  chatHistory(chatId: $chatId, limit: $limit) {
    events { id message { id role clientMessageId content
      attachments { id filename signedUrl } } }
  }
}
"""
CREATE_UPLOAD = """
mutation useAgentChatCreateUploadMutation($input: CreateAppChatUploadInput!) {
  createAppChatUpload(input: $input) { uploadId uploadUrl uploadHeaders { name value } }
}
"""
REQUEST_OTP = """
mutation useRequestSmsOtpMutation(
  $phoneNumber: String!, $marketingConsent: Boolean!, $turnstileToken: String,
  $preferSms: Boolean!, $allowTextToSignIn: Boolean!, $timezone: String
) {
  requestSmsOtp(phoneNumber: $phoneNumber, marketingConsent: $marketingConsent,
    turnstileToken: $turnstileToken, preferSms: $preferSms,
    allowTextToSignIn: $allowTextToSignIn, timezone: $timezone) { bindingToken }
}
"""
VERIFY_OTP = """
mutation useVerifySmsOtpMutation(
  $phoneNumber: String!, $code: String!, $bindingToken: String!,
  $timezone: Timezone!, $appPasskey: Boolean!
) {
  verifySmsOtp(phoneNumber: $phoneNumber, code: $code, bindingToken: $bindingToken,
    timezone: $timezone, appPasskey: $appPasskey) {
    __typename
    ... on AuthSession { secretToken user { name } }
    ... on AuthError { status }
  }
}
"""


def login():
    phone = input("رقم الموبايل بالكود الدولي (+20...): ").strip()
    turnstile = input("توكن Turnstile لو معاك (سيبه فاضي لو مفيش): ").strip() or None
    data = gql(REQUEST_OTP, {"phoneNumber": phone, "marketingConsent": False,
                             "preferSms": True, "allowTextToSignIn": False,
                             "timezone": "Africa/Cairo", "turnstileToken": turnstile})
    binding = ((data or {}).get("requestSmsOtp") or {}).get("bindingToken")
    if not binding:
        print("طلب الكود فشل — السيرفر طالب Turnstile")
        return None
    code = input("اكتب الكود اللي وصلك: ").strip()
    data = gql(VERIFY_OTP, {"phoneNumber": phone, "code": code, "bindingToken": binding,
                            "timezone": "Africa/Cairo", "appPasskey": False})
    out = (data or {}).get("verifySmsOtp") or {}
    token = out.get("secretToken")
    if token:
        open("instinct_token.txt", "w").write(token)
    return token


def upload_file(token, path):
    data = open(path, "rb").read()
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    inp = {"mimeType": mime, "byteSize": len(data),
           "sha256": base64.b64encode(hashlib.sha256(data).digest()).decode(),
           "filename": os.path.basename(path)}
    out = gql(CREATE_UPLOAD, {"input": inp}, token=token)
    up = (out or {}).get("createAppChatUpload") or {}
    if not up.get("uploadUrl"):
        return None
    headers = {h["name"]: h["value"] for h in up.get("uploadHeaders") or []}
    headers.setdefault("Content-Type", mime)
    r = requests.put(up["uploadUrl"], data=data, headers=headers, timeout=120)
    return up.get("uploadId") if r.status_code in (200, 204) else None


def history_events(token, chat_id):
    data = gql(HISTORY, {"chatId": chat_id, "limit": 30}, token=token)
    return ((data or {}).get("chatHistory") or {}).get("events") or []


def main():
    token = TOKEN
    if token == "PUT_YOUR_TOKEN_HERE":
        if os.path.exists("instinct_token.txt"):
            token = open("instinct_token.txt").read().strip()
        else:
            token = input("حط التوكن (أو سيبه فاضي للدخول برقم الموبايل): ").strip() or login()
            if not token:
                return
    data = gql(SESSION_Q, token=token)
    user = ((data or {}).get("authSession") or {}).get("user")
    if not user:
        print("التوكن مش شغال أو الجلسة منتهية")
        return
    print("أهلاً", user.get("name") or "")
    data = gql(GET_OR_CREATE, token=token)
    chat_id = ((data or {}).get("getOrCreatePersistentChat") or {}).get("id")
    if not chat_id:
        print("ما قدرتش أفتح المحادثة")
        return
    seen = {ev["message"]["id"] for ev in history_events(token, chat_id)
            if ev.get("message") and ev["message"].get("id")}
    print("الشات مفتوح. اكتب رسالتك، /img مسار لصورة، /exit للخروج\n")
    while True:
        msg = input("انت: ").strip()
        if not msg:
            continue
        if msg == "/exit":
            break
        upload_ids = []
        if msg.startswith("/img "):
            path = msg[5:].strip()
            uid = upload_file(token, path)
            if not uid:
                print("فشل رفع الصورة")
                continue
            upload_ids = [uid]
            msg = input("رسالة مع الصورة (أو سيبها فاضية): ").strip()
        cmid = str(uuid.uuid4())
        inp = {"message": msg, "source": "APP", "clientMessageId": cmid}
        if upload_ids:
            inp["uploadIds"] = upload_ids
        if not gql(SEND, {"input": inp}, token=token):
            continue
        got_at = None
        for i in range(60):
            time.sleep(4)
            for ev in history_events(token, chat_id):
                m = ev.get("message") or {}
                if not (m.get("content") or m.get("attachments")):
                    continue
                if m.get("attachments") and not any(a.get("signedUrl") for a in m["attachments"]):
                    continue  # لسه بيتحضّر
                if m.get("id") in seen or m.get("clientMessageId") == cmid:
                    continue
                seen.add(m["id"])
                if m.get("content"):
                    print("Instinct:", m["content"])
                for a in m.get("attachments") or []:
                    if a.get("signedUrl"):
                        try:
                            blob = requests.get(a["signedUrl"], timeout=60).content
                            name = a.get("filename") or "instinct-file"
                            open(name, "wb").write(blob)
                            print("اتحفظ ملف:", name)
                        except Exception:
                            print("فشل تنزيل المرفق:", a.get("filename"))
                if got_at is None:
                    got_at = i
            if got_at is not None and i - got_at >= 5:
                break
        print()


if __name__ == "__main__":
    main()
