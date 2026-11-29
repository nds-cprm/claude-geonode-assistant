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
