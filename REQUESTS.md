# Instinct 0.6.8 — Request Catalogue (static + live probes, 2026-12-13)

APK `Instinct_0.6.8_apks_Patched_0_ffps.apk` (51MB), package `co.instinct.mobile`,
Expo React Native (Hermes bundle), Relay GraphQL. AI assistant app: agent chat,
vault (passwords), trusted networks, finance, Spotify, files, voice calls.
173 GraphQL operations in bundle. Introspection blocked (internal server error).

## Endpoint (live-verified)

`POST https://api.instinct.com/-/api/graphql`
Body: `{"query": "...", "variables": {...}}` (Relay documents, full text).
Headers: `Content-Type: application/json`, `Authorization: Bearer <secretToken>`,
`X-Instinct-Client` (mobile). Auth expiry signalled via `X-Instinct-Auth-Error`
response header (`access_expired`). Files host: files.instinct.com.
Staging: app.staging.instinct.co / files.staging.instinct.co. Web: app.instinct.com
(same API base https://api.instinct.com/-/api, GraphQL = base + /graphql).

Live probes (no token): authSession query → 200 `{"data":{"authSession":null}}`;
send mutation with valid input shape → 401 `unauthorized` (httpStatus 401);
bad input fields → 422 GRAPHQL_VALIDATION_FAILED naming the field.

## Auth

- SMS OTP signup/login (US numbers only per strings): mutation
  `requestSmsOtp(phoneNumber, marketingConsent, consentCopyVersion,
  turnstileToken, preferSms, preferredChannel, allowTextToSignIn,
  deviceIntegrity, timezone)` → `{bindingToken, deliveryChannel,
  resendAfterSeconds, canSendWhatsApp, canSendImessage, textToSignIn{...}}`.
  Turnstile + Play Integrity (deviceIntegrity) required — hard from a script.
- `verifySmsOtp(phoneNumber, code, bindingToken, timezone, name, inviteToken,
  passkeyCallbackUrl, appPasskey)` → union AuthSession { secretToken, user }
  | AuthError { status }. secretToken stored as `instinct_auth_token`,
  sent as Bearer.
- Passkey login: beginDirectPasskeyLogin / finishAppDirectPasskeyLogin /
  finishAppPasskeyLogin / redeemNativePasskeyLogin; PasskeyLoginChallenge.
- Session check: `query useAuthSessionQuery { authSession { user { id name
  email roles enabledFeatureFlags onboardingStep profilePictureUrl
  phoneNumber } } }`.
- Signup profile: submitSignupProfile(name, email, birthDate, gender).
  Invite links: resolveInviteLink(token). CLI login approval:
  cliLoginRequest/approveCliLogin (+ Product variants). App Attest:
  useAppAttestServerChallenge/Register.

## Agent chat

- `mutation { getOrCreatePersistentChat(source: APP) { id title source
  status pendingTurnStartedAt } }`
- `mutation ($input: SendPersistentChatMessageInput!) {
  sendPersistentChatMessage(input: $input) { chatId wakeId ingressEventId
  queuedMessage { id content createdAt clientMessageId threadId
  appChatIngressEventId location{lat lng} attachments{...} } } }`
  Input (validation-verified live): `{message: String, source: APP,
  clientMessageId: String}` — chatId/content/text are unknown fields.
- History: `query ($chatId: ID!, $source: ChatSource, $limit: Int,
  $cursor: String) { chat(chatId){...} chatHistory(chatId, source, limit,
  cursor) { pendingTurnStartedAt cursor changeCursor events { id type
  createdAt message { id role ingressEventId clientMessageId readAt content
  origin { kind agentId agentKind agentDisplayName } } } } }`
- Incremental: `chatHistoryChanges(chatId, since) { cursor hasMore changes
  { eventId deleted event {...} } }`; threads: chatThreads(chatId, limit,
  cursor); search: useChatThreadSearchQuery.
- Live stream: `mutation { createClientEventsTicket { ticket expiresAt
  streamUrl } }` (SSE ticket). Uploads: useAgentChatCreateUploadMutation
  (uploadHeaders). Drafts: updateDraftField(chatId, eventId, value).
  Stop: InstinctContextStopSessionMutation / authStopSession.

## Other operation groups (names in bundle)

Vault (useVaultQuery/Upsert/Delete/LoadSubfield, share/approval/fill/handoff
requests), TrustedNetworks (join links, accept/decline, groups), Finance
(connect/link/disconnect, consent), WorkspaceConnections (Google, Outlook,
Notion, Linear, Slack, GitHub, Granola, Whoop, Stripe Link, Shop Wallet),
OnePassword, Spotify disconnect, WhatsApp channel, iMessage line, voice call
PIN, location (observation/delete), contacts on Instinct, referrals,
telemetry ingest, training-data preference, account deletion, phone change.

## Client

`instinct_client.py` (requests-only): token → session check → getOrCreate
chat → send message → poll history for reply. Unauthenticated paths tested
live; authenticated send/history await the user's own token test.

## HAR capture (user-supplied, 2026-12-13)

160 entries: 126 GraphQL POSTs, 3x GET /client-events/ticket-stream
(text/event-stream, no query params — ticket via header/cookie flow),
PUT /-/api/mobile/registration (device registration: platform, appVersion,
build, osVersion, hardwareId, notificationToken, access flags...),
POST /-/api/mobile/connected/notifications, DELETE /-/api/mobile/context/
{calendar,contacts,health} + /-/api/mobile/history/health, S3 presigned
upload PUT (spearstreet-prod-blobs), hosted files on
filerevision-<id>.instinctusercontent.com.

Real headers: Authorization Bearer, x-instinct-client: android,
x-instinct-app-version: 0.6.8, x-instinct-app-build: 35,
x-instinct-runtime-version, x-instinct-update-id, x-request-id,
User-Agent: okhttp/4.12.0.

Chat polling in practice: useChatHistoryChangesQuery x32 +
useChatHistoryAfterQuery (variables chatId/after/limit) x32, plus the SSE
ticket-stream. Real send input keys: source, message, draftEdits,
clientMessageId, uploadIds; reactions send {source, message:"", reaction:
{targetEventId, emoji, remove}}.

## HAR captures 2+3 (file send/receive, image receive, 2026-12-13)

Attachments are always kind:"file" (image/jpeg, text/html, audio/mp4 voice
notes with waveform + durationMs). Fields: id, kind, mimeType, filename,
byteSize, width, height, signedUrl (CloudFront large-payloads), thumbhash,
thumbUrl, screenUrl, waveform, durationMs, uploadState (PROCESSING ->
signedUrl null until ready), uploadFailureCode. Upload input same for all
types: {mimeType, byteSize, sha256, filename[, waveform]}. Send input:
{source, message, draftEdits, clientMessageId, uploadIds}. Also seen:
GET /-/api/mobile/client-config.
