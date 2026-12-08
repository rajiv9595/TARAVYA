# TARAVYA Mobile (Expo SDK 58)

Native iOS & Android client for **TARAVYA Classical Jyotish & Horology** (`Engine v1.4.0`), sharing types, calculations, and Archival Parchment tokens directly with Web via `@taravya/shared`.

---

## 1. Local LAN Testing Against FastAPI Uvicorn

1. Start the FastAPI backend listening on all interfaces (`0.0.0.0`):
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
   ```
2. Configure `Mobile/.env` with your computer's LAN IPv4 address (for real devices via Expo Go) or Android emulator loopback (`http://10.0.2.2:8080`):
   ```env
   EXPO_PUBLIC_APP_ENV=development
   EXPO_PUBLIC_API_BASE_URL=http://192.168.1.42:8080
   ```
3. Launch Expo Metro from the monorepo root or `Mobile/`:
   ```bash
   npm --workspace=@taravya/mobile run start
   ```
   Scan the QR code in Expo Go (Android) or Camera (iOS). Pressing **`r`** in Metro reloads JS bundles without restarting the server.

---

## 2. Switching to Hosted Cloud Backend (Zero Code Edits)

Every native release profile resolves `EXPO_PUBLIC_API_BASE_URL` cleanly via [`Mobile/src/lib/env.ts`](src/lib/env.ts) (`resolveMobileApiBaseUrl`). No TypeScript files need modification when moving from local LAN to Render, Google Cloud Run, Railway, or Fly.io.

Update the HTTPS URLs in [`Mobile/eas.json`](eas.json):
- `build.preview.env.EXPO_PUBLIC_API_BASE_URL` → staging backend URL (e.g. `https://staging-api.taravya.in`)
- `build.production.env.EXPO_PUBLIC_API_BASE_URL` → production backend URL (e.g. `https://api.taravya.in`)

---

## 3. Building Preview APK & Production AAB via EAS

Run all EAS commands from inside `Mobile/`:

```bash
cd Mobile
npx eas-cli login
```

- **Internal Preview APK (direct Android sideloading against staging HTTPS):**
  ```bash
  npx eas-cli build --platform android --profile preview
  ```
- **Production App Bundle (`.aab` for Google Play / `.ipa` for App Store with auto-increment):**
  ```bash
  npx eas-cli build --platform all --profile production
  ```

---

## 4. Verification Commands

From the repository root (`TARAVYA/`):
```bash
npm run test:mobile
npm run typecheck:mobile
npm run lint:mobile
```
