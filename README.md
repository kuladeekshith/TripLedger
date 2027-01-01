# TripLedger
Shared trip expense tracker. Run locally with `python server.py` and open http://localhost:8000.

## Railway
Deploy this repository using the Dockerfile. Attach a persistent volume at `/data`. Set `TRIP_DB=/data/trip.db` and `TRIP_ACCESS_CODE` to a strong private group password in Railway Variables before exposing the service. Generate a public HTTPS domain in Networking. Do not commit database files or passwords. Keep one replica for SQLite. All group members with the code can edit and delete records. Export CSV periodically. Hosting usage limits may apply.

## Shared trip details
Use **Trip details → Add details / Edit details** to enter the destination, departure and return dates, meeting point, travel arrangements, accommodation, day-wise itinerary and notes. All details are optional and stored alongside the existing expenses in the same SQLite database. Existing records are not changed. Concurrent edits are protected against accidental overwrites; if the plan changes on another device while editing, reopen the editor. The CSV export remains an expense-only export.

## Multiple trips
Before entering the access code, select or type a trip name and press **Save & continue**. A new trip is created only after successful authentication; an existing name reopens the same trip. All trip members share the same configured access code. Once signed in, **Switch trip** shows saved trips. Payments, people, trip details, totals, settlements and CSV exports are scoped by trip. The first startup after this update copies the previous single-trip ledger into Tirumala and creates an empty Sabarimala trip. It preserves the original tables and existing detail values, supplies an undated editable Tirumala itinerary where details were missing, and marks the migration complete in one transaction. No exact dates, booking identifiers or names are preloaded for the new trip.

On the dashboard, select **+ New trip**, type a unique trip name and click **Save trip**. The newly created trip opens immediately with an empty ledger, while other trips remain unchanged. Duplicate names are rejected; use **Switch trip** to open an existing one. The same shared access code remains in effect.

The trip chooser renders all saved trips as matching cards in the top two-column grid once authenticated, including newly created trips. Before authentication, only the two example trip shortcuts and the new-trip card are shown; any other name can be entered without exposing the full saved trip list publicly. The duplicate saved-trip row is no longer displayed.
