# TripLedger
Shared trip expense tracker. Run locally with `python server.py` and open http://localhost:8000.

## Railway
Deploy this repository using the Dockerfile. Attach a persistent volume at `/data`. Set `TRIP_DB=/data/trip.db` and `TRIP_ACCESS_CODE` to a strong private group password in Railway Variables before exposing the service. Generate a public HTTPS domain in Networking. Do not commit database files or passwords. Keep one replica for SQLite. All group members with the code can edit and delete records. Export CSV periodically. Hosting usage limits may apply.

## Shared trip details
Use **Trip details → Add details / Edit details** to enter the destination, departure and return dates, meeting point, travel arrangements, accommodation, day-wise itinerary and notes. All details are optional and stored alongside the existing expenses in the same SQLite database. Existing records are not changed. Concurrent edits are protected against accidental overwrites; if the plan changes on another device while editing, reopen the editor. The CSV export remains an expense-only export.
