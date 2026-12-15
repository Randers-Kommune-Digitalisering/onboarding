# Onboarding

[**Formål**](#formål) | [**Features**](#features) | [**Afhængigheder**](#afhængigheder) | [**Udvikling**](#udvikling)

## Formål

Onboarding er en webapplikation der understøtter nye medarbejdere i deres onboardingforløb. Ledere og administratorer kan tilrettelægge forløb for medarbejdere, tildele opgaver og følge op på dem.

## Features

#### - :clipboard: Onboardingforløb og opgaver
Medarbejdere kan se deres eget forløb og tilhørende opgaver. Ledere og administratorer kan oprette og administrere forløb, tildele opgaver og følge deres status.

#### - :bookmark_tabs: Skabeloner
Forløbs- og opgaveskabeloner gør det muligt at genbruge indhold, når nye onboardingforløb og opgaver oprettes.

#### - :paperclip: Ressourcer til opgaver
Filer og andre ressourcer kan knyttes til opgaver og skabeloner, så medarbejdere kan hente relevant materiale.

#### - :email: Velkomstmails og opgavebeskeder
Ledere og administratorer kan sende en tilpasset velkomstmail med et link til medarbejderens forløb. Når nye opgaver tildeles, kan systemet sende samlede beskeder til medarbejderen og den opgaveansvarlige.

#### - :calendar: Mødeindkaldelser ved booking
Når en opgave oprettes med en booking, eller bookingen ændres, sendes en Outlook-kompatibel mødeindkaldelse (30 minutter, dansk tid) til medarbejderen og den opgaveansvarlige. Medarbejderen får kun en indkaldelse, hvis forløbet er startet. Indkaldelser samles ikke: hver booking og hver modtager får sin egen mail. Den sendes med den daglige mailudsendelse (`POST /api/cron/send-planned-mails`). Hvis bookingen ændres eller fjernes, før mailen er sendt, opdateres eller slettes den ventende mail. Hvis den allerede er sendt, opdateres eller aflyses den eksisterende kalenderaftale. Slettes opgaven, sendes en aflysning for indkaldelser, der allerede er sendt. Skifter opgaven ansvarlig, får den nye ansvarlige en indkaldelse, og den tidligere ansvarlige får en aflysning. Planlagte og sendte indkaldelser vises på opgavekortet sammen med de øvrige notifikationer.

#### - :bell: Påmindelser
Systemet kan sende den opgaveansvarlige en samlet besked om opgaver, der starter næste dag, og sende påmindelser om overskredne opgaver til medarbejderen og den opgaveansvarlige. Påmindelser om overskredne opgaver gentages tidligst efter tre dage.

#### - :link: Tidsbegrænset ekstern adgang
Adgang til et forløb kan anmodes om og deles via et tidsbegrænset link, så eksterne brugere kan se forløbet, opgaver og tilknyttede ressourcer.

## Afhængigheder

### Applikation

- **Frontend:** [Vue](https://vuejs.org/) og [Vite](https://vite.dev/).
- **Backend:** [Python](https://www.python.org/) og [Flask](https://flask.palletsprojects.com/).
- **Database:** [PostgreSQL](https://www.postgresql.org/).

### Eksterne tjenester

- **Login og roller:** [Keycloak](https://www.keycloak.org/) via OpenID Connect.
- **Medarbejderoplysninger:** [Microsoft Graph](https://learn.microsoft.com/graph/overview) bruges til at hente medarbejderdata. Data caches lokalt i en CSV-fil og opdateres, når filen mangler eller er mere end 24 timer gammel.
- **Lederoplysninger:** Hentes fra den konfigurerede SFTP-kilde og gemmes lokalt i en CSV-fil.
- **E-mail:** Afsendes via organisationens SMTP-server med `rk-digi`-pakken.

### Konfiguration

Backendens indstillinger læses fra miljøvariabler. Ved lokal udvikling kan de placeres i en lokal `.env`-fil, som ikke må tilføjes til versionsstyring. I drift skal adgangskoder, klienthemmeligheder og cookie-nøglen leveres via en godkendt hemmelighedsløsning.

| Variabel | Formål |
|---|---|
| `POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASS` | Forbindelse til PostgreSQL. Porten er fastsat til `5432`. |
| `KEYCLOAK_URL`, `KEYCLOAK_CLIENT_ID`, `KEYCLOAK_CLIENT_SECRET` | Keycloak-login. |
| `COOKIE_SECRET` | Signering af session-cookie. Skal være en hemmelig, sikker værdi. |
| `AZURE_CLIENTID`, `AZURE_TENANTID`, `AZURE_CLIENTSECRET` | Adgang til Microsoft Graph for medarbejderdata. |
| `AZURE_CSV_PATH` | Placering af medarbejderdata-cache. Standard: `/data/azure.csv`. |
| `SFTP_HOST`, `SFTP_USER`, `SFTP_PASS` | Adgang til SFTP-kilden med oplysninger om ansvarlige. |
| `SD_CSV_PATH` | Placering af den lokale CSV-fil med ansvarlige. Standard: `/data/sd.csv`. |
| `MAIL_SMTP_SERVER`, `MAIL_SMTP_SENDER`, `MAIL_SMTP_PASSWORD` | SMTP-server, afsenderadresse og adgangskode til e-mail. |
| `MAIL_SMTP_PORT` | SMTP-port. Standard: `587`. |
| `ONBOARDING_BASE_URL` | Applikationens basisadresse, der bruges i links i e-mails. Standard: `http://onboarding.data.randers.dk`. |
| `PORT`, `DEBUG` | Flask-port (standard `8080`) og debug-tilstand (standard slået fra). |

SMTP-porten kan også læses fra `SMTP_PORT`, og SMTP-serveren fra `SMTP_SERVER`, hvis de tilsvarende `MAIL_SMTP_*`-variabler ikke er sat. `DISABLE_KEYCLOAK` er kun beregnet til lokal udvikling og må ikke aktiveres i et eksponeret miljø.

### Mødeinvitationer via e-mail

Den lokale `rkdigi.EmailSender` kan valgfrit sende en Outlook-kompatibel kalenderinvitation sammen med mailens tekst og eventuelle bilag. Angiv `meeting=MeetingInvitation(start=..., end=...)` ved `send_email` (eller `send_email_async`). Begge tidspunkter skal have tidszone, og slut skal være efter start. Mailens emne bruges som mødetitel, afsenderen som arrangør og alle modtagere (inklusive cc) som deltagere. Tidspunkterne konverteres til UTC i invitationen. Uden `meeting` ændres den almindelige mail ikke.

## Udvikling

### Lokal kørsel

Sørg først for, at nødvendige miljøvariabler til database, login og de tjenester, du vil bruge, er sat. Backend og frontend startes i hver sit PowerShell-vindue fra projektets rodmappe.

1. Installer Python-afhængigheder:
   ```powershell
   python -m pip install -r python\src\requirements.txt
   python -m pip install -r requirements-dev.txt
   ```
2. Start backend:
   ```powershell
   python python\src\main.py
   ```
3. I et andet vindue, start frontendens udviklingsserver:
   ```powershell
   cd vue
   npm install
   npm run dev
   ```

Frontendens udviklingsserver kører som standard på `http://localhost:3000` og videresender API-kald til backend på port `8080`. Portene kan ændres med `VUE_PORT` og `BACKEND_PORT` i `vue/.env`.

### Kørsel med Docker

Fra projektets rodmappe:

```powershell
docker build -t onboarding .
docker run --env-file .env -p 8080:8080 onboarding
```

`.env` skal indeholde den nødvendige backendkonfiguration. Del eller commit ikke filen, hvis den indeholder hemmeligheder.

### Tests og lint

Kør tests fra projektets rodmappe:

```powershell
pytest
```

Kør projektets Flake8-kontroller:

```powershell
flake8 --ignore=E501,W293,W503,W504,E711,E712 python/src tests --show-source
```

### API og drift

- `GET /healthz` – sundhedstjek.
- `GET /metrics` – Prometheus-målinger.
- `GET /api/userinfo` – indlogget brugers oplysninger og roller.
- `/api/forloeb`, `/api/opgave`, `/api/forlobsskabelon`, `/api/opgaveskabelon` og `/api/ressource` – administration af forløb, opgaver, skabeloner og ressourcer.
- `GET /api/mitforloeb` – medarbejderens eget forløb.
- `/api/external/*` – adgang til delte forløb og tilhørende indhold.
- `POST /api/cron/send-planned-mails` – afsendelse af planlagte beskeder om nye opgaver samt mødeindkaldelser/aflysninger for bookinger.
- `POST /api/cron/notify-upcoming-tasks` – besked om opgaver, der starter næste dag; tiltænkt daglig kørsel.
- `POST /api/cron/notify-expired-tasks` – påmindelser om overskredne opgaver.

De tre cron-endpoints er undtaget fra almindeligt Keycloak-login og adgang hertil bør derfor begrænses i driftskonfiguration (nginx/gateway api).

### Faste værdier

- **Påmindelsesinterval for overskredne opgaver:** mindst tre dage, fastsat i [mail_controller.py](python/src/controllers/mail_controller.py).
- **Maksimal størrelse på en upload:** 20 MiB, fastsat i [config.py](python/src/utils/config.py).
- **PostgreSQL-port:** `5432`, fastsat i [db_connection.py](python/src/utils/db_connection.py).
