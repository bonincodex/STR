import re

# Read the original file
with open('templates/analysis_result.html', 'r', encoding='utf-8') as f:
    content = f.read()

# Define the correct scripts block
correct_scripts = r'''{% block scripts %}
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script>
    // Projection Chart
    const projectionCtx = document.getElementById('projectionChart').getContext('2d');
    const projectionChart = new Chart(projectionCtx, {
        type: 'line',
        data: {
            labels: ['Year 1', 'Year 2', 'Year 3', 'Year 4', 'Year 5'],
            datasets: [{
                label: 'Annual Cash Flow',
                data: [
                    {{ analysis.monthly_cash_flow * 12 }},
                    {{ analysis.monthly_cash_flow * 12 * 1.03 }},
                    {{ analysis.monthly_cash_flow * 12 * 1.06 }},
                    {{ analysis.monthly_cash_flow * 12 * 1.09 }},
                    {{ analysis.monthly_cash_flow * 12 * 1.12 }}
                ],
                borderColor: 'rgb(75, 192, 192)',
                backgroundColor: 'rgba(75, 192, 192, 0.2)',
                tension: 0.1
            }]
        },
        options: {
            responsive: true,
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        callback: function(value) {
                            return '$' + value.toLocaleString();
                        }
                    }
                }
            }
        }
    });

    // Cash Flow Chart
    const cashFlowCtx = document.getElementById('cashFlowChart').getContext('2d');
    const cashFlowChart = new Chart(cashFlowCtx, {
        type: 'doughnut',
        data: {
            labels: ['Income', 'Expenses', 'Cash Flow'],
            datasets: [{
                data: [
                    {{ analysis.monthly_rental_income }},
                    {{ analysis.monthly_expenses }},
                    {{ analysis.monthly_cash_flow }}
                ],
                backgroundColor: [
                    'rgb(40, 167, 69)',
                    'rgb(220, 53, 69)',
                    'rgb(0, 123, 255)'
                ]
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

    // ROI Chart
    const roiCtx = document.getElementById('roiChart').getContext('2d');
    const roiChart = new Chart(roiCtx, {
        type: 'bar',
        data: {
            labels: ['This Property', 'Market Average', 'S&P 500'],
            datasets: [{
                label: 'ROI %',
                data: [{{ analysis.roi }}, 8.5, 10.0],
                backgroundColor: [
                    {% if analysis.roi > 10 %}
                    'rgb(40, 167, 69)',
                    {% elif analysis.roi > 5 %}
                    'rgb(255, 193, 7)',
                    {% else %}
                    'rgb(220, 53, 69)',
                    {% endif %}
                    'rgb(108, 117, 125)',
                    'rgb(0, 123, 255)'
                ]
            }]
        },
        options: {
            responsive: true,
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        callback: function(value) {
                            return value + '%';
                        }
                    }
                }
            }
        }
    });

    function exportAnalysis() {
        var modal = document.createElement('div');
        modal.id = 'exportModal';
        modal.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;';
        modal.innerHTML = '<div style="background:white;padding:30px;border-radius:10px;max-width:400px;width:90%;"><h4 style="margin-bottom:20px;">Export Analysis Report</h4><p style="margin-bottom:20px;color:#666;">Choose your preferred format:</p><div style="display:flex;flex-direction:column;gap:10px;"><button onclick="exportAsPDF()" style="padding:12px;background:#007bff;color:white;border:none;border-radius:5px;cursor:pointer;"><i class="fas fa-file-pdf"></i> Export as PDF (Print)</button><button onclick="exportAsCSV()" style="padding:12px;background:#28a745;color:white;border:none;border-radius:5px;cursor:pointer;"><i class="fas fa-file-csv"></i> Export as CSV</button><button onclick="exportAsExcel()" style="padding:12px;background:#17a2b8;color:white;border:none;border-radius:5px;cursor:pointer;"><i class="fas fa-file-excel"></i> Export as Excel</button><button onclick="closeExportModal()" style="padding:12px;background:#6c757d;color:white;border:none;border-radius:5px;cursor:pointer;margin-top:10px;">Cancel</button></div></div>';
        document.body.appendChild(modal);
    }

    function closeExportModal() {
        var modal = document.getElementById('exportModal');
        if (modal) modal.remove();
    }

    function exportAsPDF() {
        closeExportModal();
        window.print();
    }

    function exportAsCSV() {
        closeExportModal();
        var data = [
            ['Field', 'Value'],
            ['Property Address', '{{ property.address }}'],
            ['Purchase Price', '${{ "{:,.0f}".format(property.price) }}'],
            ['Bedrooms', '{{ property.bedrooms }}'],
            ['Bathrooms', '{{ property.bathrooms }}'],
            ['Square Feet', '{{ property.square_feet }}'],
            ['Monthly Cash Flow', '${{ "{:,.2f}".format(analysis.monthly_cash_flow) }}'],
            ['Annual Income', '${{ "{:,.2f}".format(analysis.annual_income) }}'],
            ['Cap Rate', '{{ "%.2f"|format(analysis.cap_rate) }}%'],
            ['ROI', '{{ "%.2f"|format(analysis.roi) }}%'],
            ['Tax Benefits', '${{ "{:,.2f}".format(analysis.tax_benefits) }}']
        ];
        var csvRows = [];
        for (var i = 0; i < data.length; i++) {
            csvRows.push('"' + data[i][0] + '","' + data[i][1] + '"');
        }
        var csvContent = csvRows.join('\n');
        var blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
        var url = window.URL.createObjectURL(blob);
        var a = document.createElement('a');
        a.href = url;
        a.download = 'property_analysis.csv';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        window.URL.revokeObjectURL(url);
    }

    function exportAsExcel() {
        closeExportModal();
        var analysisData = {
            address: '{{ property.address }}',
            price: {{ property.price }},
            property_type: '{{ property.property_type }}',
            bedrooms: {{ property.bedrooms }},
            bathrooms: {{ property.bathrooms }},
            square_feet: {{ property.square_feet }},
            monthly_cash_flow: {{ analysis.monthly_cash_flow }},
            annual_income: {{ analysis.annual_income }},
            monthly_expenses: {{ analysis.monthly_expenses }},
            cap_rate: {{ analysis.cap_rate }},
            roi: {{ analysis.roi }},
            tax_benefits: {{ analysis.tax_benefits }},
            recommendation: '{{ analysis.recommendation }}'
        };
        var form = document.createElement('form');
        form.method = 'POST';
        form.action = '/export/analysis/excel';
        form.style.display = 'none';
        var input = document.createElement('input');
        input.type = 'hidden';
        input.name = 'data';
        input.value = JSON.stringify(analysisData);
        form.appendChild(input);
        document.body.appendChild(form);
        form.submit();
        document.body.removeChild(form);
    }
</script>
{% endblock %}'''

# Replace the scripts block
pattern = r'\{% block scripts %\}.*?\{% endblock %\}'
new_content = re.sub(pattern, correct_scripts, content, flags=re.DOTALL)

# Write the file with Unix line endings
with open('templates/analysis_result.html', 'w', encoding='utf-8', newline='\n') as f:
    f.write(new_content)

print("Scripts block replaced successfully!")
