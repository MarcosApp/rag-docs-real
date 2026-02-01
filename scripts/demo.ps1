$baseUrl = "http://127.0.0.1:8000"
$samplePath = Join-Path $PSScriptRoot "..\sample.txt"

Write-Host "Uploading sample document..."
$upload = Invoke-RestMethod -Method Post -Uri "$baseUrl/upload" -Form @{ file = Get-Item $samplePath }
$docId = $upload.doc_id
Write-Host "Uploaded doc_id: $docId"

Write-Host "Indexing document..."
Invoke-RestMethod -Method Post -Uri "$baseUrl/index/$docId" | Out-Host

Write-Host "Asking a question..."
$body = @{ question = "Where are uploads stored?"; top_k = 5; max_context_chunks = 4 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$baseUrl/ask" -ContentType "application/json" -Body $body | Out-Host
