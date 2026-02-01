// Modal functions
function openAddModal() {
    document.getElementById('addModal').style.display = 'block';
    const today = new Date().toISOString().split('T')[0];
    document.getElementById('purchase_date').value = today;
}

function closeAddModal() {
    document.getElementById('addModal').style.display = 'none';
}

window.onclick = function(event) {
    const modal = document.getElementById('addModal');
    if (event.target == modal) {
        closeAddModal();
    }
}

document.addEventListener('keydown', function(event) {
    if (event.key === 'Escape') {
        closeAddModal();
    }
});

// Auto-dismiss alerts after 5 seconds
document.addEventListener('DOMContentLoaded', function() {
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(alert => {
        setTimeout(() => {
            alert.style.transition = 'opacity 0.5s ease';
            alert.style.opacity = '0';
            setTimeout(() => alert.remove(), 500);
        }, 5000);
    });
});

// Format currency inputs
const currencyInputs = document.querySelectorAll('input[type="number"][step="0.01"]');
currencyInputs.forEach(input => {
    input.addEventListener('blur', function() {
        if (this.value) {
            this.value = parseFloat(this.value).toFixed(2);
        }
    });
});

// Performance chart updater
let performanceChartInstance = null;

function updatePerformanceChart(period) {
    fetch(`/api/performance/${period}`)
        .then(response => response.json())
        .then(data => {
            if (performanceChartInstance) {
                performanceChartInstance.data.labels = data.labels;
                performanceChartInstance.data.datasets[0].data = data.invested;
                performanceChartInstance.data.datasets[1].data = data.portfolio;
                performanceChartInstance.data.datasets[2].data = data.gain;
                performanceChartInstance.update();
            }
        })
        .catch(error => console.error('Error updating chart:', error));
}

// Time period selector
document.addEventListener('DOMContentLoaded', function() {
    const periodButtons = document.querySelectorAll('.period-btn');
    
    periodButtons.forEach(button => {
        button.addEventListener('click', function() {
            // Remove active class from all buttons
            periodButtons.forEach(btn => btn.classList.remove('active'));
            
            // Add active class to clicked button
            this.classList.add('active');
            
            // Update chart
            const period = this.dataset.period;
            updatePerformanceChart(period);
        });
    });
});