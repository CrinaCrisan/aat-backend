# AAT Tracker – frontend

Aplicație web responsive (telefon și calculator) pentru urmărirea ședințelor de terapie la
Asociația Autism Transilvania. Next.js 16 + Tailwind. Backend: [aat-backend](https://github.com/CrinaCrisan/aat-backend).

## Rulare locală

```bash
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Fără `NEXT_PUBLIC_API_URL`, aplicația folosește `http://<același host>:8000` (merge și de pe telefon,
în aceeași rețea). Pe Render, `NEXT_PUBLIC_API_URL` trebuie setat la URL-ul backend-ului **înainte de build**.

Conturi demo (parola `parola123`): `coordonator@aat.ro`, `conducere@aat.ro`, `terapeut.aa@aat.ro`,
`terapeut.l@aat.ro`, `terapeut.s@aat.ro`.

## Pagini

| Rol | Pagină | Ce face |
|---|---|---|
| Terapeut | `/terapeut` | ședințele de azi și următoarele 14 zile; Copil sosit → Start (cronometru „10 min : 23 sec”) → Stop → Copil predat; preluare confirmată; grupuri |
| Coordonator | `/coordonator` | panou: programări, ședințe active, terapeuți liberi, aprobări |
| | `/coordonator/programari` | orarul pe zile, import Excel, adăugare (individual / grup), modificare, anulare, absență, plecare mai devreme |
| | `/coordonator/live` | cine e în ședință, cine e programat dar nu a pornit, cine e liber; copiii; închiderea unei ședințe uitate |
| | `/coordonator/aprobari` | preluări, start/stop rapid, porniri în afara orarului: aprobă, corectează (cu motiv), respinge; istoric |
| | `/coordonator/planificare` | terapeut absent → redistribuire; probleme în orar → replanificare |
| | `/coordonator/resurse` | normă, program, blocaje, copii compatibili, disponibilitatea copiilor, grupuri, perechi interzise, concedii |
| Conducere | `/conducere`, `/conducere/live` | rapoarte (copil, terapeut, zi/săptămână/lună/an), export Excel, vedere live |

## Scenariul demo (cerințele AAT)

1. **Coordonatorul încarcă un orar mic**: Programări → Încarcă orar → „Demo 10 copii”. În weekend alege
   „O singură zi din Excel, pe o dată aleasă” (ex. vineri pe data de azi) – ziua se lucrează după programul de vineri.
2. **Doi terapeuți deschid aplicația pe telefon** (ex. A.A. și L.), marchează „Copil sosit”, pornesc și
   opresc ședințe; cronometrul arată minutele și secundele.
3. **Coordonatorul vede actualizarea live** (Vedere live se actualizează imediat prin WebSocket).
4. **Preluare cu ședința anterioară uitată deschisă**: primul terapeut nu apasă Stop; al doilea apasă Start →
   „Ședința anterioară este încă deschisă” → confirmă și alege motivul → cazul apare la Aprobări.
   **Grup de doi copii**: Programări → Adaugă programare → doi copii (ex. A.C. + A.S.) cu A.A. sau L.
5. **Conducerea exportă datele** (Rapoarte → Exportă în Excel) și verifică minutele reale și numărul de ședințe.

Demonstrația „Planner”: Planificare → L. lipsește miercuri → Previzualizează → Aplică.

## Verificare

```bash
npx tsc --noEmit && npm run lint && npm run build
```
