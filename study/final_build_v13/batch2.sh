# Single checks, sampling trials and public images on the frozen build. Run from a checkout of commit d341fd3 (v1.3). Arg 1: this folder.
S=$1; ST=$(dirname $S); export PYTHONPATH=$PWD APP_DATA_DIR=$S/tmp_data
for z in 16M 512M 2G; do $PY -m scripts.experiments.compare_verification --sizes $z --out-dir $S/checks/$z > $S/checks_$z.log 2>&1 & done
$PY $S/indep_seeds/run.py > $S/indep_seeds.log 2>&1 &
$PY $S/interior_checks/run.py > $S/interior_checks.log 2>&1 &
wait
$PY -m scripts.experiments.corpus_eval --corpus-dir $ST/corpora --out-dir $S/corpus_brew > $S/corpus_brew.log 2>&1 &
PATH=$JPEG_BIN:$PATH $PY -m scripts.experiments.corpus_eval --corpus-dir $ST/corpora --out-dir $S/corpus_libjpeg > $S/corpus_libjpeg.log 2>&1 &
wait
