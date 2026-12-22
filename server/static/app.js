"use strict";
const $ = (s, el = document) => el.querySelector(s);
let lotCourant = null, minuteur = null, series = [];
const ETATS = { depot: "envoi", analyse: "analyse en cours…", pret: "à valider", traitement: "rangement en cours…", kavita: "rangé — mise à jour de Kavita…", fini: "terminé" };
const EN_COURS = ["depot", "analyse", "traitement", "kavita"];
const TYPES = { ln: "light novel", manga: "manga", "manga-epub": "manga EPUB → CBZ" };

async function api(chemin, options = {}) {
  const r = await fetch(chemin, { cache: "no-store", ...options });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r.json();
}

async function chargerEtat() {
  const e = await api("/api/etat");
  $("#etat-kavita").textContent = (e.kavita ? "Kavita connecté" : "Kavita : clé API absente (analyse à lancer à la main)") + ` · ${e.series} fiches`;
}

async function chargerLots() {
  const liste = await api("/api/lots");
  $("#lots").replaceChildren(...liste.map(l => {
    const li = document.createElement("li");
    const a = document.createElement("a");
    a.textContent = `${new Date(l.cree * 1000).toLocaleString("fr-FR")} — ${l.fichiers} fichier(s), ${ETATS[l.etat] || l.etat}`;
    a.onclick = () => ouvrir(l.id);
    li.append(a);
    return li;
  }));
}

// ---------- dépôt ----------
const zone = $("#zone");
["dragenter", "dragover"].forEach(t => zone.addEventListener(t, e => { e.preventDefault(); zone.classList.add("survol"); }));
["dragleave", "drop"].forEach(t => zone.addEventListener(t, e => { e.preventDefault(); zone.classList.remove("survol"); }));
zone.addEventListener("drop", e => envoyer(e.dataTransfer.files));
$("#choix").addEventListener("change", e => { envoyer(e.target.files); e.target.value = ""; });

function envoyer(fichiers) {
  fichiers = [...fichiers].filter(f => /\.(epub|cbz)$/i.test(f.name));
  if (!fichiers.length) return alert("Seuls les fichiers .epub et .cbz sont acceptés.");
  const donnees = new FormData();
  fichiers.forEach(f => donnees.append("fichiers", f, f.name));
  const xhr = new XMLHttpRequest(), barre = $("#envoi");
  barre.hidden = false;
  xhr.upload.onprogress = e => { barre.value = e.loaded / e.total; };
  xhr.onload = () => {
    barre.hidden = true;
    if (xhr.status !== 200) return alert("Envoi refusé : " + xhr.responseText);
    ouvrir(JSON.parse(xhr.responseText).id);
    chargerLots();
  };
  xhr.onerror = () => { barre.hidden = true; alert("Envoi interrompu"); };
  xhr.open("POST", "/api/lots");
  xhr.send(donnees);
}

// ---------- lot ----------
async function ouvrir(id) {
  lotCourant = id;
  series = await api("/api/series");
  await rafraichir();
}

async function rafraichir() {
  clearTimeout(minuteur);
  if (!lotCourant) return;
  const id = lotCourant;
  let lot = null;
  try {
    lot = await api(`/api/lots/${id}`);
    if (id !== lotCourant) return;
    afficher(lot);
  } catch (e) {
    console.error(e);
  } finally {
    // On continue à suivre le lot tant qu'il est en cours, même après une erreur passagère
    if (id === lotCourant && (!lot || EN_COURS.includes(lot.etat))) minuteur = setTimeout(rafraichir, 2000);
  }
  if (lot && !EN_COURS.includes(lot.etat)) chargerLots();
}

function afficher(lot) {
  $("#lot").hidden = false;
  $("#lot-id").textContent = lot.id;
  $("#lot-etat").textContent = ETATS[lot.etat] || lot.etat;
  const modifiable = lot.etat === "pret";
  $("#valider").disabled = !modifiable || !lot.fichiers.some(f => f.etat !== "fait" && !f.ignorer);
  $("#supprimer").disabled = ["analyse", "traitement", "kavita"].includes(lot.etat);
  $("#journal").textContent = lot.journal.join("\n");
  // Ne pas reconstruire une carte pendant qu'on y tape
  if (document.activeElement?.closest?.(".fichier") && modifiable) return;
  $("#fichiers").replaceChildren(...lot.fichiers.map(f => carte(f, modifiable)));
}

function options(select, items, valeur) {
  select.replaceChildren(...items.map(([v, t]) => {
    const o = document.createElement("option");
    o.value = v; o.textContent = t; o.selected = v === valeur;
    return o;
  }));
}

function carte(f, modifiable) {
  const el = $("#modele-fichier").content.firstElementChild.cloneNode(true);
  $(".nom", el).textContent = f.nom;
  $(".type", el).textContent = TYPES[f.type] || "?";
  const statut = $(".statut", el);
  statut.textContent = { fait: "rangé", erreur: "erreur", refuse: "refusé", analyse: "", depot: "…" }[f.etat] ?? f.etat;
  statut.className = `badge statut ${f.etat}`;
  if (!statut.textContent) statut.remove();
  el.classList.toggle("ignore", !!f.ignorer);
  const liste = (ul, items) => ul.replaceChildren(...(items || []).map(t => Object.assign(document.createElement("li"), { textContent: t })));
  liste($(".problemes", el), [...(f.problemes || []), ...(f.etat === "erreur" || f.etat === "refuse" ? [f.message] : [])]);
  liste($(".avertissements", el), f.avertissements);
  if (!f.type) { $(".grille", el).remove(); return el; }

  const lib = f.type === "ln" ? "ebook" : "manga";
  const choixSerie = $(".serie", el);
  options(choixSerie, [["", "— nouvelle série (AniList) —"],
    ...series.filter(s => s.lib === lib).map(s => [s.cle, `${s.nom}${s.dossier !== s.nom ? " (" + s.dossier + ")" : ""}`])], f.cle || "");
  const nouvelle = !f.cle;
  el.querySelectorAll(".anilist").forEach(l => { l.hidden = !nouvelle; });
  const props = f.propositions || [];
  options($(".propositions", el), props.length ? props.map((p, i) => [String(i), `${p.name} — ${p.writers.join(", ")}${p.volumes ? " · " + p.volumes + " t." : ""}`]) : [["", "aucune"]],
    String(props.findIndex(p => f.nouvelle && p.anilist === f.nouvelle.anilist)));
  $(".dossier", el).value = f.dossier || "";
  $(".tome", el).value = f.tome ?? "";
  $(".traducteur", el).value = f.traducteur || "";
  $(".nom-final", el).value = f.nom_final || "";
  $(".remplacer", el).checked = !!f.remplacer;
  $(".ignorer", el).checked = !!f.ignorer;
  if (nouvelle && f.nouvelle) {
    const n = f.nouvelle;
    $(".fiche", el).innerHTML = "";
    const a = Object.assign(document.createElement("a"), { href: n.anilist, target: "_blank", rel: "noopener", textContent: n.name });
    $(".fiche", el).append(a, ` · ${[...n.writers, ...n.artists].join(", ")} · ${n.genres.join(", ")} · ${n.age}`);
  }

  if (!modifiable || f.etat === "fait") {
    el.querySelectorAll("input, select").forEach(i => { i.disabled = true; });
    return el;
  }
  const envoyer = async changements => {
    try {
      await api(`/api/lots/${lotCourant}/fichiers/${f.id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(changements),
      });
    } catch (e) { alert(e.message); }
    document.activeElement?.blur();
    rafraichir();
  };
  choixSerie.onchange = () => envoyer(choixSerie.value ? { cle: choixSerie.value, nom_choisi: null }
    : { cle: null, nouvelle: props[0] || null, nom_choisi: null });
  $(".propositions", el).onchange = e => envoyer({ nouvelle: props[+e.target.value], dossier_choisi: null, nom_choisi: null });
  $(".recherche", el).onkeydown = async e => {
    if (e.key !== "Enter" || !e.target.value.trim()) return;
    try {
      const res = await api(`/api/anilist?q=${encodeURIComponent(e.target.value)}&ln=${f.type === "ln"}`);
      if (!res.length) return alert("Aucun résultat sur AniList");
      f.propositions = res;
      envoyer({ propositions: res, nouvelle: res[0], dossier_choisi: null, nom_choisi: null });
    } catch (err) { alert(err.message); }
  };
  $(".dossier", el).onchange = e => envoyer({ dossier_choisi: e.target.value.trim() || null, nom_choisi: null });
  $(".tome", el).onchange = e => envoyer({ tome: e.target.value === "" ? null : +e.target.value, nom_choisi: null });
  $(".traducteur", el).onchange = e => envoyer({ traducteur: e.target.value.trim() || null });
  $(".nom-final", el).onchange = e => envoyer({ nom_choisi: e.target.value.trim() || null });
  $(".remplacer", el).onchange = e => envoyer({ remplacer: e.target.checked });
  $(".ignorer", el).onchange = e => envoyer({ ignorer: e.target.checked });
  return el;
}

$("#valider").onclick = async () => {
  if (!confirm("Ranger les fichiers dans la bibliothèque Kavita ?")) return;
  try { await api(`/api/lots/${lotCourant}/valider`, { method: "POST" }); } catch (e) { alert(e.message); }
  rafraichir();
};
$("#fermer").onclick = () => { clearTimeout(minuteur); lotCourant = null; $("#lot").hidden = true; };
$("#supprimer").onclick = async () => {
  if (!confirm("Supprimer ce lot et les fichiers déposés (la bibliothèque n'est pas touchée) ?")) return;
  try { await api(`/api/lots/${lotCourant}`, { method: "DELETE" }); } catch (e) { return alert(e.message); }
  $("#fermer").onclick();
  chargerLots();
};

chargerEtat();
chargerLots();
