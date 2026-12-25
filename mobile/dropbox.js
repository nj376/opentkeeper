// Dropbox from a static page: PKCE sign-in, no server and no secret.
import { APP_KEY } from "./config.js";

const TOKEN_URL = "https://api.dropboxapi.com/oauth2/token";
const STORE = "opentkeeper.dropbox"; // {refresh, access, expires}
const PENDING = "opentkeeper.signin"; // {state, verifier}, between leaving and coming back
const here = () => location.origin + location.pathname;

const load = (key) => JSON.parse(localStorage.getItem(key) ?? "null");
const save = (key, value) => localStorage.setItem(key, JSON.stringify(value));

export class DropboxError extends Error {
  constructor(code, detail = "") {
    super(`${code} ${detail}`.trim());
    this.code = code; // offline, signed_out, conflict, refused
  }
}

const base64url = (bytes) =>
  btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
const random = () => base64url(crypto.getRandomValues(new Uint8Array(32)));

export const isSignedIn = () => Boolean(load(STORE));

export async function signIn() {
  const pending = { state: random(), verifier: random() };
  save(PENDING, pending);
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(pending.verifier));
  location.assign("https://www.dropbox.com/oauth2/authorize?" + new URLSearchParams({
    client_id: APP_KEY, response_type: "code", redirect_uri: here(), state: pending.state,
    code_challenge: base64url(new Uint8Array(digest)), code_challenge_method: "S256",
    token_access_type: "offline", scope: "files.content.read files.content.write",
  }));
}

// To call at each start. True when the page comes back from Dropbox with an access.
export async function finishSignIn() {
  const answer = new URLSearchParams(location.search);
  if (!answer.has("code") && !answer.has("error")) return false;
  const pending = load(PENDING);
  localStorage.removeItem(PENDING);
  history.replaceState(null, "", here()); // the code must not stay in the address
  if (!pending || answer.get("state") !== pending.state) throw new DropboxError("refused", "state");
  if (answer.has("error")) throw new DropboxError("refused", answer.get("error"));
  const token = await askToken({
    grant_type: "authorization_code", code: answer.get("code"),
    code_verifier: pending.verifier, redirect_uri: here(),
  });
  keep(token, token.refresh_token);
  return true;
}

export async function signOut() {
  try {
    if (isSignedIn()) await call("https://api.dropboxapi.com/2/auth/token/revoke");
  } finally {
    localStorage.removeItem(STORE);
  }
}

const keep = (token, refresh) =>
  save(STORE, { refresh, access: token.access_token, expires: Date.now() + token.expires_in * 1000 });

async function send(url, options) {
  try {
    return await fetch(url, { method: "POST", cache: "no-store", ...options });
  } catch {
    throw new DropboxError("offline");
  }
}

async function askToken(fields) {
  const response = await send(TOKEN_URL, { body: new URLSearchParams({ client_id: APP_KEY, ...fields }) });
  if (response.ok) return response.json();
  const detail = await response.text();
  // Only a dead authorization signs out: a passing failure must not.
  if (fields.grant_type === "refresh_token" && detail.includes("invalid_grant")) {
    localStorage.removeItem(STORE);
    throw new DropboxError("signed_out");
  }
  throw new DropboxError("refused", detail);
}

export async function renew() {
  const kept = load(STORE);
  if (!kept) throw new DropboxError("signed_out");
  keep(await askToken({ grant_type: "refresh_token", refresh_token: kept.refresh }), kept.refresh);
}

async function call(url, headers = {}, body = undefined) {
  if ((load(STORE)?.expires ?? 0) < Date.now() + 60_000) await renew();
  const once = () =>
    send(url, { headers: { Authorization: `Bearer ${load(STORE)?.access}`, ...headers }, body });
  let response = await once();
  if (response.status === 401) {
    await renew();
    response = await once();
  }
  return response;
}

const argument = (value) => ({ "Dropbox-API-Arg": JSON.stringify(value) }); // ASCII paths only

// {bytes, rev}, or null when the file does not exist.
export async function read(path) {
  const response = await call("https://content.dropboxapi.com/2/files/download", argument({ path }));
  if (response.ok) {
    const { rev } = JSON.parse(response.headers.get("Dropbox-API-Result"));
    return { bytes: new Uint8Array(await response.arrayBuffer()), rev };
  }
  const detail = await response.text();
  if (response.status === 409 && detail.includes("path/not_found")) return null;
  throw new DropboxError("refused", detail);
}

// Write over exactly the version that was read (`rev`), or create when `rev` is null.
// Throws "conflict" when the file has changed since, and then nothing is written.
export async function write(path, bytes, rev) {
  const response = await call(
    "https://content.dropboxapi.com/2/files/upload",
    { "Content-Type": "application/octet-stream", ...argument({
      path, mode: rev ? { ".tag": "update", update: rev } : "add", autorename: false, strict_conflict: true,
    }) },
    bytes,
  );
  if (response.ok) return (await response.json()).rev;
  const detail = await response.text();
  throw new DropboxError(response.status === 409 && detail.includes("conflict") ? "conflict" : "refused", detail);
}
