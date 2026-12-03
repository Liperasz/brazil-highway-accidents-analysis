import collect_prf


HTML = '''
<table>
<tr><td>Documento CSV de multas 2019</td><td><a href="https://drive.google.com/file/d/ABC_123-x/view">Baixar planilha</a></td></tr>
<tr><td>Acidentes 2019 (Agrupados por pessoa)</td><td><a href="https://drive.google.com/file/d/PESSOA1/view">Baixar planilha</a></td></tr>
</table>
'''


def test_discover_parses_fines_rows(monkeypatch):
    monkeypatch.setattr(collect_prf, 'fetch_page', lambda: HTML)

    found = collect_prf.discover_drive_ids()

    assert found['multas'] == {2019: 'ABC_123-x'}
    assert found['Agrupados por pessoa'] == {2019: 'PESSOA1'}


def test_fines_skip_when_hash_matches(tmp_path, monkeypatch):
    monkeypatch.setattr(collect_prf, 'PRF_RAW_DIR', tmp_path / 'raw')
    monkeypatch.setattr(collect_prf, 'PRF_CSV_DIR', tmp_path / 'csv')

    raw = tmp_path / 'raw' / 'fines' / '2019'
    raw.mkdir(parents=True)
    file = raw / 'fines_2019.csv'
    file.write_text('a;b\n1;2\n')
    entry = {'drive_id': 'X', 'raw_sha256': collect_prf.file_sha256(file), 'raw_name': file.name}

    def fail(*args, **kwargs):
        raise AssertionError('não deveria baixar')

    monkeypatch.setattr(collect_prf.gdown, 'download', fail)

    path = collect_prf.download_fines_year(2019, 'X', entry, force=False)

    assert path == file


def test_count_csv_rows_streaming(tmp_path):
    path = tmp_path / 'x.csv'
    path.write_text('a;b\n1;2\n3;4\n5;6\n')

    assert collect_prf.count_csv_rows(path) == 3


def test_detect_archive_kind_by_magic_bytes(tmp_path):
    zip_file = tmp_path / 'a.csv'
    zip_file.write_bytes(b'PK\x03\x04rest')
    rar_file = tmp_path / 'b.csv'
    rar_file.write_bytes(b'Rar!\x1a\x07\x00rest')
    csv_file = tmp_path / 'c.zip'
    csv_file.write_text('a;b\n1;2\n')

    assert collect_prf.detect_archive_kind(zip_file) == 'zip'
    assert collect_prf.detect_archive_kind(rar_file) == 'rar'
    assert collect_prf.detect_archive_kind(csv_file) == 'csv'

    try:
        collect_prf.assert_text_file(rar_file)
    except RuntimeError:
        pass
    else:
        raise AssertionError('rar não pode passar por csv')


def test_one_failing_year_does_not_stop_loop(monkeypatch):
    calls = []

    def fake_collect(year, drive_id, entry, force):
        calls.append(year)
        if year == 2008:
            raise RuntimeError('dns')

    monkeypatch.setattr(collect_prf, 'collect_fines_year', fake_collect)
    monkeypatch.setattr(collect_prf, 'save_manifest', lambda manifest: None)

    failed = collect_prf.run_collection(['fines'], [2007, 2008, 2009], {}, {}, False)

    assert calls == [2007, 2008, 2009]
    assert failed == ['fines 2008']
