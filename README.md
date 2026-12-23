# STR Investment Analysis System v3.1

<p align="center">
  <strong>🏠 智能短租投资分析与税务优化平台</strong><br>
  <em>AI-Powered Short-Term Rental Investment Analysis & Tax Optimization Platform</em>
</p>

---

## 📋 Overview

The STR Investment Analysis System is a comprehensive platform for analyzing short-term rental (STR) investment opportunities. It combines AI-powered market analysis, financial modeling with tax optimization, and automated property discovery to help investors identify the best STR investments.

### Key Features

- 🔍 **Property Discovery** - Automated discovery and tracking of investment opportunities
- 📊 **AI-Powered Analysis** - Market analysis using Google Gemini and GPT-4
- 💰 **Financial Modeling** - Comprehensive ROI calculations with tax benefits
- 🏛️ **Tax Optimization** - Cost segregation and depreciation analysis
- 📈 **Portfolio Tracking** - Monitor and manage your investment portfolio
- 📤 **Multi-Format Export** - Export reports as PDF, CSV, or Excel
- 📋 **Detailed Reports** - Interactive detailed property analysis reports
- 🔔 **Smart Alerts** - Telegram and email notifications for new opportunities
- 🌐 **Multi-Language** - English and Chinese language support

---

## 🚀 Quick Start

### Prerequisites

- Python 3.10+
- PostgreSQL 15+ (or SQLite for development)
- Redis 7+ (optional, for caching)
- Google Gemini API key

### Installation

```bash
# Clone the repository
git clone https://github.com/your-org/str-investment-system.git
cd str-investment-system

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your settings

# Initialize database
python run.py --init-db

# Start the server
python run.py
```

### Running the System

```bash
# Start FastAPI server (default)
python run.py

# Start Flask dashboard only
python run.py --mode dashboard

# Start both servers
python run.py --mode both

# Development mode with auto-reload
python run.py --debug

# Run tests
python run.py --test
```

---

## 📁 Project Structure

```
STR/
├── src/
│   ├── api/                    # FastAPI REST API
│   │   └── main.py             # API endpoints
│   ├── core/
│   │   ├── models/             # Data models
│   │   │   ├── property.py     # Property entity
│   │   │   ├── market.py       # Market entity
│   │   │   ├── analysis.py     # Analysis results
│   │   │   ├── user.py         # User management
│   │   │   └── portfolio.py    # Portfolio tracking
│   │   ├── scoring/            # Scoring engine
│   │   │   └── scoring_engine.py
│   │   └── services/           # Business logic
│   │       ├── analysis_service.py
│   │       └── financial_service.py
│   ├── infrastructure/
│   │   ├── database/           # Database layer
│   │   │   ├── connection.py   # DB connection
│   │   │   └── repository.py   # Data access
│   │   ├── cache/              # Redis caching
│   │   └── ai/                 # AI integrations
│   └── config.py               # Configuration
├── tests/
│   ├── unit/                   # Unit tests
│   └── integration/            # Integration tests
├── templates/                  # HTML templates
├── static/                     # Static assets
├── locales/                    # i18n translations
├── data/                       # Local data storage
├── logs/                       # Application logs
├── PRD/                        # Product requirements
├── run.py                      # Application entry point
├── requirements.txt            # Python dependencies
└── .env.example                # Environment template
```

---

## 🔧 API Reference

### Base URL
```
http://localhost:8000/api/v1
```

### Documentation
- Swagger UI: `http://localhost:8000/api/docs`
- ReDoc: `http://localhost:8000/api/redoc`

### Endpoints

#### Properties
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/properties` | List all properties |
| POST | `/properties` | Create new property |
| GET | `/properties/{id}` | Get property details |
| PUT | `/properties/{id}` | Update property |
| DELETE | `/properties/{id}` | Delete property |

#### Analysis
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/analysis/score` | Analyze and score property |
| POST | `/analysis/financial` | Calculate financial projections |
| GET | `/analysis/{id}` | Get analysis results |
| POST | `/analysis/market` | Get market analysis |

#### Portfolio
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/portfolio` | Get portfolio summary |
| POST | `/portfolio/properties` | Add property to portfolio |
| GET | `/portfolio/performance` | Get portfolio performance |

#### Markets
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/markets` | List all markets |
| GET | `/markets/{state}` | Get markets by state |

---

## 📊 Scoring System

Properties are scored across 4 dimensions (100 points total):

| Dimension | Points | Weight | Description |
|-----------|--------|--------|-------------|
| Regulatory | 25 | 25% | STR legality, permits, taxes |
| Physical | 25 | 25% | Property features, condition |
| Market | 30 | 30% | Location, demand, competition |
| Financial | 20 | 20% | Revenue, ROI, appreciation |

### Grades
- **A (85+)**: Excellent investment opportunity
- **B (70-84)**: Good investment with solid fundamentals
- **C (55-69)**: Moderate opportunity, review carefully
- **D (40-54)**: Significant concerns exist
- **F (<40)**: Does not meet investment criteria

---

## 💰 Financial Modeling

The system calculates comprehensive financial projections:

### Revenue
- Gross Annual Revenue
- Platform Fees (Airbnb/VRBO)
- Net Rental Income

### Expenses
- Mortgage Payment
- Property Taxes
- Insurance
- HOA Fees
- Utilities
- Management Fees
- Cleaning Costs
- Maintenance Reserve

### Tax Benefits
- Bonus Depreciation (60% for 2024)
- Cost Segregation Analysis
- Annual Depreciation
- Tax Savings

### ROI Metrics
- Cash-on-Cash Return
- Total Return (with tax benefits)
- Cap Rate
- 5-Year IRR

---

## 🏛️ Tax Optimization

The system optimizes STR investments for tax benefits:

### Cost Segregation
- Identifies personal property for accelerated depreciation
- Typical 20-30% of building value

### Bonus Depreciation
- 60% for 2024 (phasing down annually)
- Applied to personal property identified in cost seg

### Passive Loss Strategy
- Up to $25,000 passive loss allowance
- Full deduction for Real Estate Professionals

---

## 🔒 Security

- JWT-based authentication
- Password hashing with bcrypt
- Role-based access control (RBAC)
- API rate limiting
- Environment variable secrets
- HTTPS enforcement (production)

---

## 🌍 Internationalization

The system supports:
- **English** (default)
- **Chinese Simplified** (中文)

Language files in `/locales/`:
```
locales/
├── en/
│   ├── common.json
│   └── dashboard.json
└── zh/
    ├── common.json
    └── dashboard.json
```

---

## 📈 Monitoring

### Health Checks
- `GET /health` - System health status
- `GET /api/v1/status` - API component status

### Metrics
- Prometheus metrics (optional)
- Application logs in `/logs/`

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 📞 Support

- Documentation: `/docs`
- Issues: GitHub Issues
- Email: support@example.com

---

<p align="center">
  <strong>Built with ❤️ for STR Investors</strong>
</p>
