# noske-fcs

This repository provides a deployment of the [mquery-sru](https://github.com/czcorpus/mquery-sru) for ACDH-CH public corpora.

It uses github actions to run a following workflow:

* Clone the [mquery-sru v0.4.0 release](https://github.com/czcorpus/mquery-sru/releases/tag/v0.4.0).
* Adjust its Dockerfile so it includes corpora from existing docker images defined in the `preDockerfile`
  and copies data from them according to the `postDockerfile`.
* Include into the build config the `confgen.py` script and the `corpora.yml` file which are used to dynamically
  build the `corpora-resources` section of the
  [mquery-sru's config file](https://github.com/czcorpus/mquery-sru/blob/main/config-reference.md)
  upon its container startup.
* Build the docker image and push it to the docker hub.

The deployment is available under [https://fcs.acdh.oeaw.ac.at/](https://fcs.acdh.oeaw.ac.at/) e.g.

* [https://fcs.acdh.oeaw.ac.at/?operation=explain&version=2.0&x-fcs-endpoint-description=true](https://fcs.acdh.oeaw.ac.at/?operation=explain&version=2.0&x-fcs-endpoint-description=true)
* [https://fcs.acdh.oeaw.ac.at/?query=Vater](https://fcs.acdh.oeaw.ac.at/?query=Vater)

## Endpoint configuration

* Open the `config.json` and adjust the `serverInfo` section.
* Save, commit, push, run the build action.

## Adding additional corpora

* If the corpus is a part of a publicly available docker image, then define an alias to it
  in the `preDockerfile` and add a data copy command to the `postDockerfile` (see the sample code in these files)
* Edit the `corpora.yaml` providing all configuration properties for the new corpus
  (see comments inside the file)
* Commit, push, run the build action.

## Adding dse-static digital editions

* See the README in the `dse-static-pipeline` directory.
* Once you built the docker image, continue as described in the previous chapter.

## TL;DR

```shell
cd dse-static-pipeline
uv run create_verticals.py config.yaml -e=dse-static
```

## Links

* [mquery-sru](https://github.com/czcorpus/mquery-sru)
* [CLARIN FCS 2.0 spec](https://clarin-eric.github.io/fcs-misc/fcs-core-2.0-specs/fcs-core-2.0.html)
* [CLARIN FCS validator](https://fcs-validator.data.saw-leipzig.de/)
* [Sketch Engine corpora config file reference](https://www.sketchengine.eu/documentation/corpus-configuration-file-all-features/)
* [Hannes's gitlab.oeaw.ac.at repositories](https://gitlab.oeaw.ac.at/acdh-ch/hpirker/)
* [noske-fcs namespace in Rancher](https://rancher.acdh-dev.oeaw.ac.at/dashboard/c/c-m-6hwgqq2g/explorer/namespace/noske-fcs#Workloads)

## Compiling corpora from a vertical

```shell
compilecorp /var/lib/manatee/registry/{corporaName}
```

## ACDH corpus-search noske instance

ACDH all-corpora noske instance is using the docker image build by this repo.

To make it pick it up:

* Update the <https://github.com/acdh-oeaw/corpus-search/blob/main/Dockerfile#L5> (the `CORPLIST` env var)
* Make sure <https://github.com/acdh-oeaw/corpus-search/actions/workflows/starter.yaml> is being run.
  If not (e.g. because no changes to the `CORPLIST` env var were made), then run it manually.
* Redeploy the [noske-fcs/corpus-search-prod](https://rancher.acdh-dev.oeaw.ac.at/dashboard/c/c-m-6hwgqq2g/explorer/apps.deployment/noske-fcs/corpus-search-prod#pods)
  workflow (unfortunatelly when it's done automatically from the Github Workflow, the new image is not pulled).

## Typesense

`dse-static-pipeline/populate_typesense.py` indexes the vertical files (`dse-static-pipeline/data/*.vrt`)
into the Typesense collection `united_corpora`, with **one document per sentence** (`<s>`).
Project metadata (title, landing page) is read from the matching `*.yml` files; chapter URL, title and
language from the `<chapter>` attributes. Tokens are joined by whitespace, except after a `<g/>` marker.
See `dse-static-pipeline/example_ts_doc.py` for a sample document.

Connection settings (`TYPESENSE_HOST`, `TYPESENSE_API_KEY`, …) are set at the top of the script.
Run it from the repository root:

```shell
# recreate the collection and index all verticals
uv run dse-static-pipeline/populate_typesense.py

# (re)index only selected verticals; other projects in the collection stay untouched
uv run dse-static-pipeline/populate_typesense.py amp hsa

# list available vertical ids
uv run dse-static-pipeline/populate_typesense.py --help
```

### Typesense-Search-Page

```shell
cd typesense-dashboard
uv run -m http.server
```

go to <http://0.0.0.0:8000/>
