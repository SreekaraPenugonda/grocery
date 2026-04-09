document.addEventListener('DOMContentLoaded', function() {
    // Get chart data from the JSON script tag
    const chartDataElement = document.getElementById('chartData');
    if (!chartDataElement) return;

    const chartData = JSON.parse(chartDataElement.textContent);

    // Stock Status Chart
    const stockCanvas = document.getElementById('stockChart');
    if (stockCanvas) {
        new Chart(stockCanvas.getContext('2d'), {
            type: 'doughnut',
            data: {
                labels: ['Normal Stock', 'Low Stock', 'Expiring Soon'],
                datasets: [{
                    data: chartData.stockData,
                    backgroundColor: ['#22c55e', '#f97316', '#dc2626'],
                    borderWidth: 2
                }]
            },
            options: {
                responsive: true,
                plugins: {
                    legend: {
                        position: 'bottom'
                    }
                }
            }
        });
    }

    // Category Chart
    const categoryCanvas = document.getElementById('categoryChart');
    if (categoryCanvas) {
        new Chart(categoryCanvas.getContext('2d'), {
            type: 'bar',
            data: {
                labels: chartData.categoryData.labels,
                datasets: [{
                    label: 'Items Count',
                    data: chartData.categoryData.data,
                    backgroundColor: '#4f46e5',
                    borderColor: '#4338ca',
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                scales: {
                    y: {
                        beginAtZero: true
                    }
                }
            }
        });
    }
});
