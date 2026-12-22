# geonode-assistant

Repositório do plugin Claude [`geonode-assistant`](geonode-assistant/README.md): skills e subagentes para configurar, personalizar, depurar e contribuir com o GeoNode 3.2+, 4.x e 5.x.

## Estrutura

```
geonode-assistant/
├── .claude-plugin/plugin.json   # nome, versão, descrição
├── README.md                    # documentação do plugin
├── agents/                      # subagentes
└── skills/                      # skills
```

## Gerar o pacote

```bash
./build.sh        # → dist/geonode-assistant-<versão>.zip
```

A versão vem de `geonode-assistant/.claude-plugin/plugin.json`; incremente-a antes de gerar um novo pacote. Os zips não são versionados.

## Publicar uma release

O workflow [`.github/workflows/release.yml`](.github/workflows/release.yml) roda o `./build.sh` no GitHub Actions:

- **Pull requests e execução manual** (aba Actions → "Build e release do plugin" → *Run workflow*): confere o `plugin.json` e o frontmatter das skills e dos agentes, gera o zip e o guarda como artefato da execução.
- **Tag `v<versão>`**: faz o mesmo, confere se a tag bate com a versão do `plugin.json` e publica o zip numa [release](https://github.com/nds-cprm/claude-geonode-assistant/releases), com notas geradas a partir dos PRs.

Para lançar uma versão, incremente `version` no `plugin.json`, integre na `main` e crie a tag:

```bash
git tag v0.3.0
git push origin v0.3.0
```

## Instalar como skills globais

```bash
./install-global.sh   # → ~/.claude/skills/<skill> e ~/.claude/agents/<agente>.md
```

Fora de um plugin não há `${CLAUDE_PLUGIN_ROOT}` nem o prefixo `geonode-assistant:` nos agentes; o script ajusta isso nas cópias instaladas, sem alterar o repositório.
