#!/usr/bin/env python3
# © 2026 @x_eert (Telegram: https://t.me/x_eert) — جميع الحقوق محفوظة
# Instinct (co.instinct.mobile) - requests-only client
# GraphQL: POST https://api.instinct.com/-/api/graphql
# Auth: Authorization: Bearer <secretToken>  (from verifySmsOtp / passkey login)
import json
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
    r = requests.post(API, json={"query": query, "variables": variables or {}},
                      headers=headers, timeout=60)
    print("HTTP", r.status_code)
    try:
        data = r.json()
    except ValueError:
        print(r.text[:1000])
        return None
    if data.get("errors"):
        print("ERRORS:", json.dumps(data["errors"], ensure_ascii=False)[:1000])
    return data.get("data")


SESSION_Q = """
query useAuthSessionQuery {
  authSession { user { id name email phoneNumber onboardingStep } }
}
"""

GET_OR_CREATE = """
mutation useAgentChatGetOrCreateMutation {
  getOrCreatePersistentChat(source: APP) { id title source status pendingTurnStartedAt }
}
"""

SEND = """
mutation useAgentChatSendPersistentChatMessageMutation($input: SendPersistentChatMessageInput!) {
  sendPersistentChatMessage(input: $input) {
    chatId wakeId ingressEventId
    queuedMessage { id content createdAt clientMessageId threadId }
  }
}
"""

HISTORY = """
query useChatHistoryQuery($chatId: ID!, $source: ChatSource, $limit: Int, $cursor: String) {
  chatHistory(chatId: $chatId, source: $source, limit: $limit, cursor: $cursor) {
    pendingTurnStartedAt cursor changeCursor
    events { id type createdAt message { id role clientMessageId content
      attachments { id kind mimeType filename signedUrl } } }
  }
}
"""

CHANGES = """
query useChatHistoryChangesQuery($chatId: ID!, $since: ID!) {
  chatHistoryChanges(chatId: $chatId, since: $since) {
    cursor hasMore
    changes { eventId deleted event { id type createdAt message { id role content } } }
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
  $phoneNumber: String!, $marketingConsent: Boolean!, $consentCopyVersion: String,
  $turnstileToken: String, $preferSms: Boolean!, $preferredChannel: SmsOtpDeliveryChannel,
  $allowTextToSignIn: Boolean!, $deviceIntegrity: DeviceIntegrityInput, $timezone: String
) {
  requestSmsOtp(phoneNumber: $phoneNumber, marketingConsent: $marketingConsent,
    consentCopyVersion: $consentCopyVersion, turnstileToken: $turnstileToken,
    preferSms: $preferSms, preferredChannel: $preferredChannel,
    allowTextToSignIn: $allowTextToSignIn, deviceIntegrity: $deviceIntegrity,
    timezone: $timezone) {
    bindingToken deliveryChannel resendAfterSeconds canSendWhatsApp canSendImessage
  }
}
"""

VERIFY_OTP = """
mutation useVerifySmsOtpMutation(
  $phoneNumber: String!, $code: String!, $bindingToken: String!, $timezone: Timezone!,
  $name: String, $inviteToken: String, $passkeyCallbackUrl: String, $appPasskey: Boolean!
) {
  verifySmsOtp(phoneNumber: $phoneNumber, code: $code, bindingToken: $bindingToken,
    timezone: $timezone, name: $name, inviteToken: $inviteToken,
    passkeyCallbackUrl: $passkeyCallbackUrl, appPasskey: $appPasskey) {
    __typename
    ... on AuthSession { secretToken user { id name email onboardingStep } }
    ... on AuthError { status }
  }
}
"""


def login():
    phone = input("رقم الموبايل بالكود الدولي (+20...): ").strip()
    turnstile = input("توكن Turnstile لو معاك (سيبه فاضي لو مفيش): ").strip() or None
    data = gql(REQUEST_OTP, {
        "phoneNumber": phone, "marketingConsent": False, "preferSms": True,
        "allowTextToSignIn": False, "timezone": "Africa/Cairo",
        "turnstileToken": turnstile,
    })
    out = (data or {}).get("requestSmsOtp") or {}
    print(out)
    binding = out.get("bindingToken")
    if not binding:
        print("طلب الكود فشل — غالباً السيرفر طالب Turnstile/Play Integrity زي التطبيق")
        return None
    code = input("اكتب الكود اللي وصلك: ").strip()
    data = gql(VERIFY_OTP, {
        "phoneNumber": phone, "code": code, "bindingToken": binding,
        "timezone": "Africa/Cairo", "appPasskey": False,
    })
    out = (data or {}).get("verifySmsOtp") or {}
    print(out.get("__typename"), out.get("user") or out.get("status"))
    token = out.get("secretToken")
    if token:
        open("instinct_token.txt", "w").write(token)
        print("اتحفظ التوكن في instinct_token.txt")
    return token


def upload_image(token, path):
    import base64
    import hashlib
    import mimetypes
    import os
    data = open(path, "rb").read()
    mime = mimetypes.guess_type(path)[0] or "image/jpeg"
    inp = {"mimeType": mime, "byteSize": len(data),
           "sha256": base64.b64encode(hashlib.sha256(data).digest()).decode(),
           "filename": os.path.basename(path)}
    out = gql(CREATE_UPLOAD, {"input": inp}, token=token)
    up = (out or {}).get("createAppChatUpload") or {}
    if not up.get("uploadUrl"):
        print("فشل إنشاء الرفع:", out)
        return None
    headers = {h["name"]: h["value"] for h in up.get("uploadHeaders") or []}
    headers.setdefault("Content-Type", mime)
    r = requests.put(up["uploadUrl"], data=data, headers=headers, timeout=120)
    print("S3 PUT", r.status_code)
    return up.get("uploadId") if r.status_code in (200, 204) else None


def main():
    import os
    token = TOKEN
    if token == "PUT_YOUR_TOKEN_HERE":
        if os.path.exists("instinct_token.txt"):
            token = open("instinct_token.txt").read().strip()
        else:
            token = input("حط التوكن (أو سيبه فاضي لتسجيل الدخول برقم الموبايل): ").strip()
            if not token:
                token = login()
                if not token:
                    return
    data = gql(SESSION_Q, token=token)
    print(json.dumps(data, ensure_ascii=False, indent=1)[:800])
    if not data or not data.get("authSession"):
        print("التوكن مش شغال أو الجلسة منتهية")
        return
    data = gql(GET_OR_CREATE, token=token)
    chat = (data or {}).get("getOrCreatePersistentChat") or {}
    chat_id = chat.get("id")
    print("chat:", chat)
    if not chat_id:
        return
    msg = input("اكتب رسالتك: ").strip()
    img = input("مسار صورة للإرفاق (سيبه فاضي لو مفيش): ").strip()
    if not msg and not img:
        return
    # baseline: mark existing messages so we only catch the new reply
    seen = set()
    data = gql(HISTORY, {"chatId": chat_id, "limit": 20}, token=token)
    for ev in ((data or {}).get("chatHistory") or {}).get("events") or []:
        m = ev.get("message") or {}
        if m.get("id"):
            seen.add(m["id"])
    cmid = str(uuid.uuid4())
    inp = {"message": msg, "source": "APP", "clientMessageId": cmid}
    if img:
        uid = upload_image(token, img)
        if uid:
            inp["uploadIds"] = [uid]
    data = gql(SEND, {"input": inp}, token=token)
    print(json.dumps(data, ensure_ascii=False, indent=1)[:1000])
    # poll history for the reply (skip our own message by clientMessageId);
    # keep collecting a bit after the first reply so image attachments arrive too
    got_reply_at = None
    for i in range(60):
        time.sleep(4)
        data = gql(HISTORY, {"chatId": chat_id, "limit": 30}, token=token)
        events = ((data or {}).get("chatHistory") or {}).get("events") or []
        for ev in events:
            m = ev.get("message") or {}
            if not (m.get("content") or m.get("attachments")):
                continue
            # attachment still processing (signedUrl null) -> retry next poll
            if m.get("attachments") and not any(a.get("signedUrl") for a in m["attachments"]):
                if m.get("id") not in seen and m.get("clientMessageId") != cmid:
                    print("مرفق لسه بيتحضّر...")
                continue
            if m.get("id") in seen:
                continue
            seen.add(m.get("id"))
            if m.get("clientMessageId") == cmid:
                continue  # دي رسالتنا احنا
            print("role:", m.get("role"))
            if m.get("content"):
                print("\nالرد:", m["content"])
            for a in m.get("attachments") or []:
                print("مرفق:", a.get("filename"), a.get("signedUrl"))
                if a.get("signedUrl"):
                    try:
                        img = requests.get(a["signedUrl"], timeout=60).content
                        name = a.get("filename") or "instinct-image.jpg"
                        open(name, "wb").write(img)
                        print("اتحفظت الصورة:", name, len(img), "bytes")
                    except Exception as ex:
                        print("فشل تنزيل الصورة:", ex)
            if got_reply_at is None:
                got_reply_at = i
        if got_reply_at is not None and i - got_reply_at >= 5:
            return
        if got_reply_at is None:
            print("... مستني الرد")
    print("الرد ما وصلش في الوقت ده، شيّك على التطبيق")


if __name__ == "__main__":
    main()
