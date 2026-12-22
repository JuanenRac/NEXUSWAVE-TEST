# Acceptance of the server

`tests/test_server_acceptance.py` starts a built NEXUSWAVE-SERVER and checks it from outside, over HTTP:

- each role reaches only its routes;
- updates are off until switched on;
- guessing a password is held back;
- accounts and the audit log survive a restart, sessions do not, and no password is written down.

```bash
# in NEXUSWAVE-SERVER: npm ci && npm run build
NEXUSWAVE_SERVER_DIR=../NEXUSWAVE-SERVER python -m unittest discover -s tests -p "test_server*.py"
```

Without `NEXUSWAVE_SERVER_DIR` the tests are skipped. CI builds the current `main` of the server.
