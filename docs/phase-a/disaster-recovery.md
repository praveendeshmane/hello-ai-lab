# Recovery
Use an encrypted storage location outside Git. Validate the SHA256 against the original export and list the archive. It should contain postgres.dump, mongo.jsonl and verified.txt. Avoid writes during backup. The databases do not share a transaction.
Recreate compatible PostgreSQL with pgvector, roles and MongoDB in an isolated environment. Follow deploy/phase-a/backup/backup.sh for the staging restore and compare document counts, chunk fingerprints, MongoDB documents and indexes. Test retrieval before any cutover. Never point the restore drill at a live database name.
The archive excludes credentials, model binaries, database users and the cluster. The original node and ECR repository were retired. Rebuild those dependencies separately if a future lab needs them.
