# VSP Security Scan Action

Tích hợp VSP SOC Premium vào CI/CD pipeline GitHub — trigger scan, enforce gate policy, post PR comment.

## Quick Start
```yaml
- name: VSP Security Scan
  uses: quynhanh1706vp-byte/vsp-scan-action@v1
  with:
    vsp_url:  ${{ secrets.VSP_URL }}
    api_key:  ${{ secrets.VSP_API_KEY }}
    profile:  'FAST'
    fail_on:  'FAIL'
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

## Inputs

| Input | Required | Default | Description |
|-------|----------|---------|-------------|
| `vsp_url` | ✅ | — | VSP Gateway URL |
| `api_key` | ✅ | — | VSP API Key (use Secrets) |
| `src_path` | ❌ | `.` | Source code path |
| `profile` | ❌ | `FAST` | `FAST` \| `PREMIUM` \| `FULL_SOC` |
| `fail_on` | ❌ | `FAIL` | `FAIL` \| `WARN` \| `never` |
| `timeout_minutes` | ❌ | `30` | Max scan wait time |
| `post_comment` | ❌ | `true` | Post PR comment |

## Outputs

| Output | Description |
|--------|-------------|
| `gate` | `PASS` \| `WARN` \| `FAIL` |
| `grade` | Security grade `A`–`F` |
| `score` | Score `0`–`100` |
| `total_findings` | Total findings count |
| `report_url` | Full HTML report URL |
| `run_id` | VSP Run ID |

## Gate Policy
```yaml
# Block pipeline on FAIL only (recommended)
fail_on: 'FAIL'

# Block on WARN or FAIL (strict mode)  
fail_on: 'WARN'

# Never block — report only
fail_on: 'never'
```

## Setup Secrets

Vào **GitHub repo → Settings → Secrets → Actions**:
```
VSP_URL     = https://vsp.yourcompany.com
VSP_API_KEY = vsp_xxxxxxxxxxxx
```

## PR Comment Example

Action tự động post comment lên PR:
```
⚠️ VSP Security Scan Results
Gate:  WARN  |  Grade: D  |  Score: 39/100
High: 100  |  Medium: 239  |  Low: 291
📄 View Full Report
```

## Supported Scan Profiles

| Profile | Tools | Time |
|---------|-------|------|
| `FAST` | SAST + Secrets | ~5 min |
| `PREMIUM` | 8 tools full | ~15 min |
| `FULL_SOC` | 8 tools + SOC | ~20 min |

## License
MIT
