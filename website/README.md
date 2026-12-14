# Repository Bootstrap — website

A standalone, statically prerendered website for [GitHub Repository Bootstrap](https://github.com/mojtaba-arvin/github-repository-bootstrap).

The page explains repository-native agent recovery through a five-scene animated diagram. Visitors can play the diagram, switch themes, and export a full loop or individual scenes as 600px or 800px GIFs. GIF generation runs entirely in the browser.

## Hosting

The site is built as static HTML and assets with TanStack Start prerendering and deployed to GitHub Pages by the workflow in `.github/workflows/deploy-website.yml`. It does not use Netlify or require a hosted application server.

## Local development

```bash
pnpm install
pnpm dev
pnpm typecheck
pnpm lint
pnpm test
pnpm build
```

GitHub Pages uses the repository base path `/github-repository-bootstrap/`; local development uses `/`.
