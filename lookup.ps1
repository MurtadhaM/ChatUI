$token = az account get-access-token --resource-type ms-graph --query accessToken -o tsv
$headers = @{ Authorization = "Bearer $token" }
$app = Invoke-RestMethod -Uri "https://graph.microsoft.com/v1.0/applications?`$filter=appId eq '62a20703-522d-44e6-80d9-db11df271076'" -Headers $headers
Write-Host "App found: $($app.value[0].id)"
$sp = Invoke-RestMethod -Uri "https://graph.microsoft.com/v1.0/servicePrincipals?`$filter=appId eq '62a20703-522d-44e6-80d9-db11df271076'" -Headers $headers
Write-Host "ServicePrincipal: $($sp.value[0].id)"
Write-Host "AppId: $($sp.value[0].appId)"
