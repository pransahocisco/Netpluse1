# NetPulse dashboard

Start FastAPI at `http://127.0.0.1:8000` from the repository root, then:

```bash
cd frontend
npm install
npm run build
npm run dev
```

Open the Vite URL printed in the terminal. The Vite development proxy forwards
`/devices` to FastAPI without rewriting the path. Keep FastAPI running.

The dashboard fetches the complete device list and derives all counts from
that response. It includes loading, empty, and retryable error states; it never
writes to the API. Device IDs are opaque strings, including UUID strings.

`npm run lint` checks the frontend. Production hosting must also route
`/devices` to FastAPI; the development proxy is not included in the static build.
