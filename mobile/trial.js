// Throwaway page of step 1: does the connection hold on the iPhone? Replaced by the real screens.
import { APP_KEY } from "./config.js";
import * as dropbox from "./dropbox.js";

const $ = (id) => document.getElementById(id);
const FILE = "/essai.txt";
const SINCE = "opentkeeper.trial.since";
const say = (text, bad = false) => {
  const item = document.createElement("li");
  item.textContent = text;
  item.className = bad ? "bad" : "";
  $("report").append(item);
};

function draw() {
  const signed = dropbox.isSignedIn();
  $("sign-in").hidden = signed;
  $("check").hidden = $("sign-out").hidden = !signed;
  const since = localStorage.getItem(SINCE);
  $("mode").textContent = (matchMedia("(display-mode: standalone)").matches || navigator.standalone
    ? "Ouverte depuis l'écran d'accueil." : "Ouverte dans le navigateur.")
    + (signed && since ? ` Connectée depuis le ${new Date(since).toLocaleString("fr")}.` : "");
}

async function attempt(work) {
  for (const button of document.querySelectorAll("button")) button.disabled = true;
  try {
    await work();
  } catch (error) {
    say(`Échec : ${error.message}`, true);
  }
  for (const button of document.querySelectorAll("button")) button.disabled = false;
  draw();
}

async function check() {
  $("report").replaceChildren();
  await dropbox.renew();
  say("Accès renouvelé sans se reconnecter.");
  const before = await dropbox.read(FILE);
  const text = before ? new TextDecoder().decode(before.bytes) : "";
  say(before ? `Fichier lu : ${text.split("\n").length - 1} ligne(s).` : "Fichier absent, il va être créé.");
  const encode = (line) => new TextEncoder().encode(`${text}${line}\n`);
  await dropbox.write(FILE, encode(`Téléphone, ${new Date().toLocaleString("fr")}`), before?.rev ?? null);
  say("Ligne ajoutée.");
  try {
    await dropbox.write(FILE, encode("CETTE LIGNE NE DOIT PAS EXISTER"), before?.rev ?? null);
    say("Échec : une version périmée a écrasé le fichier.", true);
  } catch (error) {
    if (error.code !== "conflict") throw error;
    say("Écriture sur une version périmée bien refusée.");
  }
  const after = new TextDecoder().decode((await dropbox.read(FILE)).bytes);
  if (after.startsWith(text) && after.split("\n").length === text.split("\n").length + 1) say("Tout est bon.");
  else say("Échec : le contenu relu n'est pas celui attendu.", true);
}

$("sign-in").addEventListener("click", () => attempt(dropbox.signIn));
$("check").addEventListener("click", () => attempt(check));
$("sign-out").addEventListener("click", () => attempt(dropbox.signOut));

draw();
if (!APP_KEY) {
  $("sign-in").disabled = true;
  say("La clé de l'app Dropbox n'est pas encore renseignée.", true);
} else {
  attempt(async () => {
    if (await dropbox.finishSignIn()) {
      localStorage.setItem(SINCE, new Date().toISOString());
      say("Connexion réussie.");
    }
  });
}
