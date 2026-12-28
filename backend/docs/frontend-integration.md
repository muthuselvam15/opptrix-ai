# Opptrix AI - Frontend Integration

## Backend URL
http://localhost:8000

## API Documentation
http://localhost:8000/docs

## Manual Lead Verification
POST /api/leads/{lead_id}/verify

Request body:
```json
{
  "criterion": "evidence_of_need",
  "confirmed": true,
  "note": "Manually verified business evidence.",
  "evidence_url": "https://example.com/evidence"
}
```

## Supported criteria
- evidence_of_need
- customer_profile_fit

## Important rules
- Do not send points_awarded from React.
- Backend calculates verification points.
- Note is required and cannot be empty.
- confirmed=true verifies the criterion.
- confirmed=false restores the original automatic score.
- Backend recalculates total score and tier.

## Frontend requirements
1. Add a Mark as verified button to Lead Details.
2. Collect a note and optional evidence URL.
3. Send the POST request.
4. Refresh score and tier using the API response.
5. Provide an option to undo verification.
