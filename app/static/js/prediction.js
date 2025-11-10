/**
 * Dynamic IPS field management for prediction forms
 * Shows/hides IPS fields based on SemesterAktif selection
 */

document.addEventListener('DOMContentLoaded', function () {
    const semesterField = document.getElementById('SemesterAktif');

    if (semesterField) {
        // Initialize on page load
        toggleIPSFields();

        // Update when semester changes
        semesterField.addEventListener('change', toggleIPSFields);
    }
});

function toggleIPSFields() {
    const semesterField = document.getElementById('SemesterAktif');
    const semesterAktif = parseInt(semesterField.value) || 0;

    // Show/hide IPS fields based on SemesterAktif
    for (let i = 1; i <= 8; i++) {
        const ipsField = document.getElementById(`IPS${i}`);
        const ipsGroup = ipsField ? ipsField.closest('.form-group, .mb-3, .field') : null;

        if (ipsGroup) {
            if (i <= semesterAktif) {
                ipsGroup.style.display = 'block';
                // Make required if within active semester
                ipsField.setAttribute('required', 'required');
            } else {
                ipsGroup.style.display = 'none';
                // Remove required and clear value
                ipsField.removeAttribute('required');
                ipsField.value = '';
            }
        }
    }

    // Update form labels to show which fields are active
    updateFormLabels(semesterAktif);
}

function updateFormLabels(semesterAktif) {
    const formTitle = document.querySelector('.prediction-form-title');
    if (formTitle && semesterAktif > 0) {
        formTitle.textContent = `Prediksi Kelulusan - Semester ${semesterAktif}`;
    }

    // Update helper text
    const helperText = document.querySelector('.semester-helper');
    if (helperText) {
        if (semesterAktif > 0) {
            helperText.textContent = `Masukkan nilai IPS untuk semester 1 sampai ${semesterAktif}`;
            helperText.style.display = 'block';
        } else {
            helperText.style.display = 'none';
        }
    }
}

/**
 * Form validation for prediction form
 */
function validatePredictionForm() {
    const semesterField = document.getElementById('SemesterAktif');
    const semesterAktif = parseInt(semesterField.value) || 0;

    if (semesterAktif < 1) {
        alert('Pilih semester aktif terlebih dahulu');
        semesterField.focus();
        return false;
    }

    // Check if required IPS fields are filled
    let missingIPS = [];
    for (let i = 1; i <= semesterAktif; i++) {
        const ipsField = document.getElementById(`IPS${i}`);
        if (ipsField && !ipsField.value) {
            missingIPS.push(`IPS${i}`);
        }
    }

    if (missingIPS.length > 0) {
        alert(`Harap isi nilai: ${missingIPS.join(', ')}`);
        return false;
    }

    return true;
}

/**
 * Auto-calculate IPK from IPS values
 */
function calculateIPK() {
    const semesterField = document.getElementById('SemesterAktif');
    const ipkField = document.getElementById('IPK');
    const semesterAktif = parseInt(semesterField.value) || 0;

    if (!ipkField || semesterAktif < 1) return;

    let totalIPS = 0;
    let validSemesters = 0;

    for (let i = 1; i <= semesterAktif; i++) {
        const ipsField = document.getElementById(`IPS${i}`);
        if (ipsField && ipsField.value) {
            const ipsValue = parseFloat(ipsField.value);
            if (!isNaN(ipsValue) && ipsValue >= 0 && ipsValue <= 4) {
                totalIPS += ipsValue;
                validSemesters++;
            }
        }
    }

    if (validSemesters > 0) {
        const ipk = (totalIPS / validSemesters).toFixed(2);
        ipkField.value = ipk;
    }
}

// Auto-calculate IPK when IPS values change
document.addEventListener('DOMContentLoaded', function () {
    for (let i = 1; i <= 8; i++) {
        const ipsField = document.getElementById(`IPS${i}`);
        if (ipsField) {
            ipsField.addEventListener('input', calculateIPK);
            ipsField.addEventListener('change', calculateIPK);
        }
    }
});

/**
 * CSRF token handling for AJAX requests
 */
function getCSRFToken() {
    const csrfToken = document.querySelector('meta[name=csrf-token]');
    return csrfToken ? csrfToken.getAttribute('content') : null;
}

/**
 * Predict for all students
 */
function predictAllStudents() {
    if (!confirm('Apakah Anda yakin ingin melakukan prediksi untuk semua mahasiswa? Proses ini mungkin memakan waktu beberapa saat.')) {
        return;
    }

    // Show loading state
    const button = document.querySelector('button[onclick="predictAllStudents()"]');
    const originalText = button.innerHTML;
    button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Memproses...';
    button.disabled = true;

    // Get CSRF token
    const csrfToken = getCSRFToken();

    // Make AJAX request
    fetch('/dosen/predict_all_students', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': csrfToken
        },
        body: JSON.stringify({})
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            alert(`Prediksi berhasil! ${data.processed} mahasiswa telah diprediksi.`);
            // Reload the page to show updated predictions
            window.location.reload();
        } else {
            alert('Error: ' + (data.error || 'Terjadi kesalahan saat melakukan prediksi'));
        }
    })
    .catch(error => {
        console.error('Error:', error);
        alert('Terjadi kesalahan saat melakukan prediksi. Silakan coba lagi.');
    })
    .finally(() => {
        // Restore button state
        button.innerHTML = originalText;
        button.disabled = false;
    });
}

/**
 * Submit prediction form via AJAX (optional enhancement)
 */
function submitPredictionAjax(formData) {
    const csrfToken = getCSRFToken();
    if (csrfToken) {
        formData.append('csrf_token', csrfToken);
    }

    fetch('/mahasiswa/predict', {
        method: 'POST',
        body: formData,
        headers: {
            'X-CSRFToken': csrfToken
        }
    })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                displayPredictionResult(data.result);
            } else {
                alert('Error: ' + data.message);
            }
        })
        .catch(error => {
            console.error('Error:', error);
            alert('Terjadi kesalahan saat melakukan prediksi');
        });
}

function displayPredictionResult(result) {
    const resultDiv = document.getElementById('prediction-result');
    if (resultDiv) {
        const probability = (result.probability * 100).toFixed(1);
        const label = result.label ? 'Lulus Tepat Waktu' : 'Tidak Lulus Tepat Waktu';
        const statusClass = result.label ? 'success' : 'danger';

        let html = `
            <div class="alert alert-${statusClass}">
                <h4>Hasil Prediksi</h4>
                <p><strong>Status:</strong> ${label}</p>
                <p><strong>Probabilitas:</strong> ${probability}%</p>
                <p><strong>Threshold:</strong> ${(result.threshold * 100).toFixed(1)}%</p>
        `;

        // Add feature importance if available
        if (result.feature_importance) {
            html += '<h5>Penjelasan Fitur Penting:</h5><ul>';
            for (const [feature, importance] of Object.entries(result.feature_importance)) {
                html += `<li><strong>${feature}:</strong> ${importance.toFixed(4)}</li>`;
            }
            html += '</ul>';
        }

        html += '</div>';
        resultDiv.innerHTML = html;
        resultDiv.style.display = 'block';
    }
}
