# Contributing to OpsNexa Era

1. Fork or branch from `main`.
2. Keep integration adapters strictly behind provider interfaces in `backend/app/integrations/`.
3. Never label simulated/demo responses or local database persistence as live external API or on-chain IRYS results.
4. Never commit `.env` files, API keys, private keys, or real production logs.
5. Run backend tests (`pytest`) and frontend build (`npm run build`) before opening a PR.
