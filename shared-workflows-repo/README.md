# Repositório central de workflows

Esta pasta simula um repositório separado, por exemplo `lucas-marinoto/platform-workflows`.

Em produção:

1. Copie `.github/workflows/reusable-ci.yml`, `reusable-release.yml` e `reusable-deploy.yml` para a raiz do repositório central.
2. Publique uma release/tag protegida, como `v1`, ou prefira um commit SHA imutável.
3. Autorize os repositórios consumidores em **Settings > Actions > General > Access** quando o repositório for privado.
4. No repositório da aplicação, substitua o uso local por:

```yaml
uses: lucas-marinoto/platform-workflows/.github/workflows/reusable-ci.yml@<commit-sha>
```

Os arquivos desta pasta são cópias de demonstração. GitHub Actions só reconhece workflows reutilizáveis localizados diretamente em `.github/workflows` do repositório que os hospeda.
