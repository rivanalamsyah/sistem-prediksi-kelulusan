// File: app/static/js/batch_predict.js
// Fungsi universal untuk batch predict mahasiswa, aman dari error tipe mahasiswa_id

function getSelectedMahasiswaIds() {
    // Ganti selector sesuai checkbox/tabel Anda
    return Array.from(document.querySelectorAll('input[name="mahasiswa_ids[]"]:checked'))
        .map(cb => parseInt(cb.value, 10))
        .filter(id => !isNaN(id));
}

function batchPredictMahasiswa() {
    const mahasiswa_ids = getSelectedMahasiswaIds();
    if (mahasiswa_ids.length === 0) {
        alert('Pilih minimal satu mahasiswa untuk prediksi batch!');
        return;
    }
    if (!confirm('Lanjutkan prediksi batch untuk ' + mahasiswa_ids.length + ' mahasiswa?')) return;

    // Tampilkan loading
    const btn = document.getElementById('batchPredictBtn');
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Memproses...';
    }

    // Ambil CSRF token dari meta tag atau input hidden (Flask-WTF)
    let csrfToken = '';
    // Coba dari input hidden
    const csrfInput = document.querySelector('input[name="csrf_token"]');
    if (csrfInput) csrfToken = csrfInput.value;
    // Atau dari meta tag (jika ada)
    if (!csrfToken) {
        const meta = document.querySelector('meta[name="csrf-token"]');
        if (meta) csrfToken = meta.getAttribute('content');
    }
    fetch('/dosen/model_batch_predict', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': csrfToken
        },
        body: JSON.stringify({ mahasiswa_ids })
    })
    .then(async res => {
        let data;
        let rawText = '';
        try {
            rawText = await res.text();
            data = JSON.parse(rawText);
        } catch (e) {
            // Jika gagal parse JSON, tampilkan raw response
            alert('Respon server bukan JSON.\nKode: ' + res.status + '\nIsi: ' + rawText);
            throw e;
        }
        if (res.ok && data.success) {
            alert('Batch prediksi berhasil!');
            window.location.reload();
        } else {
            let msg = (data && data.error) ? data.error : 'Batch prediksi gagal.';
            if (data && data.details) {
                msg += '\n' + data.details.map(e => `ID: ${e.mahasiswa_id}, Error: ${e.error}`).join('\n');
            }
            // Deteksi error tipe mahasiswa_id
            if (msg.toLowerCase().includes('mahasiswa_id') && msg.toLowerCase().includes('type')) {
                msg += '\nPastikan semua mahasiswa_ids yang dikirim adalah integer, bukan string.';
            }
            alert(msg);
        }
    })
    .catch(err => {
        // Error sudah ditangani di atas jika bukan JSON
        if (err && err.message && err.message.includes('Unexpected token')) return;
        alert('Terjadi error koneksi atau server.\n' + (err && err.message ? err.message : ''));
    })
    .finally(() => {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = 'Batch Predict';
        }
    });
}

// Contoh: pasang ke tombol
// <button id="batchPredictBtn" onclick="batchPredictMahasiswa()">Batch Predict</button>
