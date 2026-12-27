// Local, authenticated review only.
(async () => {
  const el = id => document.getElementById(id);
  const message = text => { el('progress').textContent = text; };
  const fail = () => {
    el('ref-player').pause();
    el('ref-player').removeAttribute('src');
    el('ref-player').load();
    document.body.textContent = 'Private session unavailable. Reopen the desk with the operator.';
  };
  const state = async () => {
    const r = await fetch('state', {cache: 'no-store'});
    if (!r.ok) throw Error();
    return r.json();
  };
  const button = (target, text, onClick) => {
    const b = document.createElement('button');
    b.textContent = text;
    b.onclick = onClick;
    el(target).append(b);
    return b;
  };
  try {
    const data = await state();
    if (data.owner) {
      document.querySelector('.access').textContent = 'Local owner review';
      el('ref-player').setAttribute('controlsList', 'nodownload');
      for (const id of ['main-edit','edit-sequence','download-edl']) el(id).hidden = true;
    }
    const last = data.jobs.at(-1);
    const ready = data.jobs.filter(j => j.state === 'ready');
    const viewing = ready.find(j => j.id === location.hash.slice(1)) || ready.at(-1);
    const busy = last && ['queued','rendering'].includes(last.state);
    el('headline').textContent = data.title + (last ? ' · Private review' : ' · Choose an opening');
    if (busy) {
      message('Rendering ' + last.version + ' · ' + last.label + ' · ' + last.id.slice(0,8));
      const poll = async () => {
        try {
          const job = (await state()).jobs.at(-1);
          if (!["queued","rendering"].includes(job.state)) location.reload();
          else setTimeout(poll, 1100);
        } catch { fail(); }
      };
      setTimeout(poll, 900);
    } else if (last?.state === 'held') {
      message('Render held for operator review. Earlier cuts remain available while access is valid.');
    } else if (!viewing || viewing === last) {
      if (data.owner) message(data.pending ?
        'Request saved for the local operator. Review the next version in a new session.' :
        'Choose one request for the local operator. This does not approve or publish the draft.');
      else message(viewing ? 'Render a revision below. Earlier cuts are preserved.' :
        'Choose one story to render a private MP4. This records no client approval.');
      for (const [action, text] of Object.entries(data.options)) {
        const b = button('choices', text, async () => {
          for (const other of el('choices').children) other.disabled = true;
          try {
            const r = await fetch('submit', {method: 'POST', headers: {'Content-Type':'application/json','X-Desk':'1'},
              body: JSON.stringify({action, parent: last?.id ?? null})});
            if (r.status === 409) return location.reload();
            if (!r.ok) throw Error();
            await r.json();
            history.replaceState(null, "", location.pathname);
            location.reload();
          } catch { fail(); }
        });
        b.dataset.action = action;
        if (!action.startsWith('open:')) {
          b.className = 'primary';
          el('choices').prepend(b);
        }
      }
    } else message('Earlier cut. Return to the latest version to revise it.');
    for (const j of ready) {
      const b = button('versions', j.version.toUpperCase()+' · '+(j.spec.frames/j.spec.fps).toFixed(2)+' s', () => {
        location.hash = j.id;
        location.reload();
      });
      b.setAttribute('aria-pressed', String(j === viewing));
    }
    if (!viewing) return;
    const {spec} = viewing;
    const url = 'reference/' + spec.file + '.mp4';
    const hash = spec.sha256;
    if (!data.owner) {
      const media = await fetch(url, {cache: 'no-store'});
      if (!media.ok) throw Error();
      const bytes = await media.arrayBuffer();
      const measured = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
        n => n.toString(16).padStart(2,'0')).join('');
      if (measured !== spec.sha256 || bytes.byteLength !== spec.bytes) throw Error();
      const download = document.createElement('a');
      download.textContent = 'Save verified MP4';
      download.download = 'review-'+viewing.version+'.mp4';
      download.href = url;
      el('versions').append(download);
    }
    const info = document.createElement('p');
    info.className = 'description';
    info.textContent = viewing.label + ' · ' + viewing.reused.filter(Boolean).length + '/' +
      viewing.reused.length + ' shots reused · SHA-256 ' + hash.slice(0,12);
    info.title = hash;
    el('versions').append(info);
    window.DESK_EDITORIAL_SAMPLE = Object.freeze(spec);
    el('cutroom').hidden = false;
    const script = document.createElement('script');
    script.src = 'cutroom.js';
    script.onload = () => {
      el('active-version').textContent = viewing.version.toUpperCase();
      el('track-type').textContent = 'Private review audio';
      el('credit-link').hidden = true;
    };
    script.onerror = fail;
    document.head.append(script);
    const timer = setInterval(async () => {
      try { await state(); } catch { clearInterval(timer); fail(); }
    }, data.owner ? 5000 : 15000);
  } catch { fail(); }
})();
