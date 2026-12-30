# IT Desk
A small local IT helpdesk and asset inventory app: tickets, internal tasks, assets, people, handover and return forms, reports and settings.

## Run (Windows)
1. Install Python 3 (tick "Add Python to PATH").
2. Double-click `Start Ticket Desk.bat`. The app opens at http://127.0.0.1:8765

Data is saved in `tickets.db` next to the app, with copies in `backups/` and, if OneDrive is set up, in `OneDrive/TicketDesk Backup`.

## Security
Made for one user on one PC. It has **no login**. Do not expose it to a network or the internet.

Never commit your database, backups or exported files.
