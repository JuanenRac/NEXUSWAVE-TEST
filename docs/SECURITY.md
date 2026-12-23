# Security

* Every message of the simulator is marked `simulated`. It is never evidence that hardware works.
* Do not point `drive` at a server in real use: its node list would hold nodes that do not exist.
* The ingest token is read from the environment, never from the command line, and is not printed.
* The token is sent only over HTTPS or to the loopback of this computer, and no redirect is followed. A self-signed certificate has to be trusted by the system first; there is no option to skip the check.
* Sending stops at the first refusal, so a wrong token is not tried again and again.
