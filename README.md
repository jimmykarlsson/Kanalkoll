# Kanalkoll

Visar när dina lag spelar och på vilken kanal, med kanalnamnen exakt som de heter i din IPTV.

- Matcher: ESPN:s öppna API (hämtas i webbläsaren).
- Kanaler: din IPTV-leverantörs tablå (XMLTV). GitHub Actions hämtar den var fjärde timme, plockar ut sportsändningar och sparar `epg.json`.

## Inställning (en gång)

1. **Settings → Secrets and variables → Actions → New repository secret**, lägg till:
   - `IPTV_HOST` = `http://your-iptv-url:port`
   - `IPTV_USER` = ditt användarnamn
   - `IPTV_PASS` = ditt lösenord
   - Andra IPTV (valfri): `IPTV2_HOST`, `IPTV2_USER`, `IPTV2_PASS`
2. Valfritt: under fliken **Variables**, `IPTV_NAME` / `IPTV2_NAME` = namn som visas i appen (t.ex. `World`). Valfritt: , `COUNTRIES` = t.ex. `SE,UK,US,DK` (landsprefixen i din kanallista).
3. **Actions → Uppdatera EPG → Run workflow**. Efter någon minut finns `epg.json` i repot.
4. **Settings → Pages → Deploy from a branch → main / root**. Appen finns sedan på `https://<användarnamn>.github.io/<repo>/`.

Om körningen misslyckas med timeout eller 403 blockerar IPTV-servern GitHubs adresser. Prova då den andra serveradressen i `IPTV_HOST`.

Lösenordet ligger bara i GitHubs hemligheter. `epg.json` innehåller bara tablådata.
