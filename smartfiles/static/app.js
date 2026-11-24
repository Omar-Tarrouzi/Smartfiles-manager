// Le jeton vit uniquement dans cette page : recharger nécessite une nouvelle connexion.
let token = '';
let historyPage = 1;
const get = (id) => document.getElementById(id);
const status = get('status');

function size(n) {
  const units = ['o', 'Ko', 'Mo', 'Go', 'To']; let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return `${n.toLocaleString('fr-FR', {maximumFractionDigits: 1})} ${units[i]}`;
}

function clearSession() {
  token = '';
  get('workspace').hidden = true;
  get('login-panel').hidden = false;
  for (const id of ['library', 'history', 'files', 'categories']) get(id).replaceChildren();
  get('count').textContent = '—';
  get('size').textContent = '—';
  get('identity').textContent = '';
  get('password').value = '';
  get('report-note').textContent = 'Lancez une analyse ou ouvrez un résultat de l’historique.';
}

async function api(path, method = 'GET', body) {
  const sessionToken = token;
  const headers = {};
  if (sessionToken) headers.Authorization = `Bearer ${sessionToken}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(`/api/v1${path}`, {method, headers,
    body: body === undefined ? undefined : JSON.stringify(body)});
  const data = await response.json();
  // Ignorer un scan arrivé après une déconnexion ou un changement de compte.
  if (token !== sessionToken) throw new Error('La session a changé.');
  if (!response.ok) {
    if (response.status === 401 && sessionToken) clearSession();
    throw new Error(data.error || 'La demande a échoué.');
  }
  return data;
}

function showReport(scan) {
  const report = scan.report;
  get('count').textContent = report.total_files.toLocaleString('fr-FR');
  get('size').textContent = size(report.total_size_bytes);
  get('categories').replaceChildren();
  for (const [name, data] of Object.entries(report.categories)) {
    const row = document.createElement('div'); row.className = 'category';
    row.textContent = `${name} · ${data.count} fichiers · ${size(data.size_bytes)}`;
    get('categories').append(row);
  }
  const fragment = document.createDocumentFragment();
  for (const file of report.files) {
    const row = document.createElement('tr');
    for (const value of [file.path, file.category, size(file.size_bytes), file.modified_at.slice(0, 10)]) {
      const cell = document.createElement('td'); cell.textContent = value; row.append(cell);
    }
    fragment.append(row);
  }
  get('files').replaceChildren(fragment);
  get('report-note').textContent = `${scan.library.name} · ${new Date(scan.created_at).toLocaleString('fr-FR')} · ${scan.total_files} fichiers. ${report.truncated ? 'Limite atteinte : résultat partiel.' : ''} ${report.warnings.length ? 'Certains éléments sont inaccessibles.' : ''}`;
}

async function loadHistory() {
  const data = await api(`/history?page=${historyPage}`);
  get('history').replaceChildren();
  if (!data.items.length) get('history').textContent = 'Aucune analyse enregistrée.';
  for (const scan of data.items) {
    const button = document.createElement('button'); button.type = 'button'; button.className = 'history-item';
    button.textContent = `${scan.library.name} · ${scan.total_files} fichiers · ${new Date(scan.created_at).toLocaleString('fr-FR')}`;
    button.addEventListener('click', async () => {
      try { showReport(await api(`/scans/${scan.id}`)); status.textContent = 'Analyse enregistrée chargée.'; }
      catch (error) { status.textContent = error.message; }
    });
    get('history').append(button);
  }
  get('page').textContent = `Page ${historyPage}`;
  get('previous').disabled = historyPage === 1;
  get('next').disabled = !data.has_next;
}

get('login-form').addEventListener('submit', async (event) => {
  event.preventDefault(); get('login-button').disabled = true;
  try {
    const data = await api('/auth/login', 'POST', {username: get('username').value, password: get('password').value});
    token = data.access_token; get('password').value = '';
    const libraries = await api('/libraries');
    get('library').replaceChildren();
    for (const library of libraries.items) get('library').add(new Option(library.name, library.id));
    get('scan-button').disabled = !libraries.items.length;
    get('library-note').textContent = libraries.items.length ? 'Le scan lit les métadonnées et conserve un inventaire.' : 'Aucune bibliothèque attribuée. Contactez l’administrateur.';
    get('identity').textContent = `Connecté : ${data.user.username}`;
    historyPage = 1; await loadHistory();
    get('login-panel').hidden = true; get('workspace').hidden = false;
    status.textContent = 'Votre espace est prêt.';
  } catch (error) { clearSession(); status.textContent = error.message; }
  finally { get('login-button').disabled = false; }
});

get('scan-form').addEventListener('submit', async (event) => {
  event.preventDefault(); get('scan-button').disabled = true; status.textContent = 'Analyse en cours…';
  try {
    const sessionToken = token;
    let job = await api(`/libraries/${get('library').value}/jobs`, 'POST', {});
    while (['queued', 'running'].includes(job.state)) {
      if (token !== sessionToken) return;
      status.textContent = `Analyse en arrière-plan · ${job.processed_files} fichiers inventoriés…`;
      await new Promise(resolve => setTimeout(resolve, 1000));
      if (token !== sessionToken) return;
      job = await api(`/jobs/${job.id}`);
    }
    if (job.state !== 'completed') throw new Error(job.error || 'Analyse interrompue.');
    const scan = await api(`/scans/${job.scan_id}`);
    showReport(scan); historyPage = 1;
    status.textContent = 'Analyse enregistrée. Aucun fichier source modifié.';
    await loadHistory();
  } catch (error) { status.textContent = error.message; }
  finally { get('scan-button').disabled = !token || !get('library').options.length; }
});

get('logout-button').addEventListener('click', async () => {
  get('logout-button').disabled = true;
  try { await api('/auth/logout', 'POST', {}); status.textContent = 'Vous êtes déconnecté.'; }
  catch (error) { status.textContent = `Session locale fermée. ${error.message}`; }
  finally { clearSession(); get('logout-button').disabled = false; }
});

for (const [id, delta] of [['previous', -1], ['next', 1]]) {
  get(id).addEventListener('click', async () => {
    historyPage += delta;
    try { await loadHistory(); } catch (error) { status.textContent = error.message; }
  });
}
