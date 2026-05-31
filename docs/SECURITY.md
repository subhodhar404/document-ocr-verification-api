# Security Notes

This service processes sensitive identity document images and registry-derived personal data. It should be deployed as an internal service behind a trusted backend, not exposed directly to public clients.

## Recommended Controls

- Keep `.env`, uploaded documents, private samples, and registry files out of Git.
- Use a strong `AI_SERVICE_SECRET` and send it only over trusted internal network paths.
- Keep `DEBUG=false` outside controlled development because debug responses can expose OCR text.
- Enforce upload size limits and request timeouts at the API gateway or backend layer.
- Delete temporary files and avoid long-term storage of uploaded citizen documents unless legally required.
- Log operational metadata carefully and avoid logging raw OCR text or registry records.
- Use official registry access only with documented legal authorization.
- Add human review for mismatches, unreadable images, and high-risk decisions.

## Public Repository Safety

Use synthetic, redacted, or legally cleared samples only. Do not commit real citizen documents or private registry exports.
