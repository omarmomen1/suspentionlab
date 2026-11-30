# Wave 22: weekend plan

`POST /api/v1/prerace/weekend-plan` (PRO). Input: lap evidence per (setup, objective: quali / race / wet) with n_laps and LOGGED/PREDICTION label, plus optional changes with expected lap gain and garage minutes. Output: the fastest setup per objective with the trade (seconds) of every other setup, a same-setup quali-vs-race table where both exist, and the two changes with the most seconds gained per garage minute. Objectives with no evidence say NO_DATA; nothing is estimated. No physics touched.
