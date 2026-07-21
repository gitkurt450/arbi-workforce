{#
    portable.sql — macro lintas-mesin (DuckDB & BigQuery)
    ------------------------------------------------------
    Beberapa fungsi SQL berbeda antara DuckDB dan BigQuery. Macro di bawah
    mendeteksi adapter aktif (target.type) lalu menghasilkan sintaks yang tepat,
    sehingga SATU model bisa dijalankan di kedua mesin tanpa diubah.

    Yang TIDAK perlu macro karena diterima keduanya:
        countif(kondisi)              (pengganti  count(*) filter (where ...))
        extract(quarter from tanggal) (pengganti  quarter(tanggal))
        extract(year from tanggal)    (pengganti  year(tanggal))
        cast(x as int64)  /  as string
        qualify, row_number, lag, nullif, coalesce, round
#}

{# ---- tipe pecahan: DOUBLE (DuckDB) vs FLOAT64 (BigQuery) ---- #}
{% macro tipe_pecahan() %}
  {%- if target.type == 'bigquery' -%}float64{%- else -%}double{%- endif -%}
{% endmacro %}


{# ---- cast aman: try_cast (DuckDB) vs safe_cast (BigQuery) ---- #}
{% macro cast_aman(kolom, tipe) %}
  {%- if target.type == 'bigquery' -%}
    safe_cast({{ kolom }} as {{ tipe }})
  {%- else -%}
    try_cast({{ kolom }} as {{ tipe }})
  {%- endif -%}
{% endmacro %}


{# ---- selisih hari: urutan argumen BERBEDA antar mesin ---- #}
{% macro selisih_hari(tgl_awal, tgl_akhir) %}
  {%- if target.type == 'bigquery' -%}
    date_diff({{ tgl_akhir }}, {{ tgl_awal }}, day)
  {%- else -%}
    date_diff('day', {{ tgl_awal }}, {{ tgl_akhir }})
  {%- endif -%}
{% endmacro %}


{# ---- potong ke awal kuartal: urutan argumen BERBEDA ---- #}
{% macro awal_kuartal(tanggal) %}
  {%- if target.type == 'bigquery' -%}
    date_trunc({{ tanggal }}, quarter)
  {%- else -%}
    date_trunc('quarter', {{ tanggal }})
  {%- endif -%}
{% endmacro %}


{# ---- potong ke awal bulan: urutan argumen BERBEDA ---- #}
{% macro awal_bulan(tanggal) %}
  {%- if target.type == 'bigquery' -%}
    date_trunc({{ tanggal }}, month)
  {%- else -%}
    date_trunc('month', {{ tanggal }})
  {%- endif -%}
{% endmacro %}


{# ---- median ---- #}
{% macro median_dari(kolom) %}
  {%- if target.type == 'bigquery' -%}
    approx_quantiles({{ kolom }}, 2)[offset(1)]
  {%- else -%}
    median({{ kolom }})
  {%- endif -%}
{% endmacro %}


{# ---- kuartil ke-1 (persentil 25) ---- #}
{% macro kuartil_bawah(kolom) %}
  {%- if target.type == 'bigquery' -%}
    approx_quantiles({{ kolom }}, 4)[offset(1)]
  {%- else -%}
    approx_quantile({{ kolom }}, 0.25)
  {%- endif -%}
{% endmacro %}


{# ---- deret kuartal: sintaks generate series SANGAT berbeda ---- #}
{% macro deret_kuartal(tgl_mulai, jumlah_kuartal) %}
  {%- if target.type == 'bigquery' -%}
    select tanggal_kuartal
    from unnest(generate_date_array(
        date_sub(date_trunc({{ tgl_mulai }}, quarter),
                 interval {{ jumlah_kuartal - 1 }} quarter),
        date_trunc({{ tgl_mulai }}, quarter),
        interval 1 quarter
    )) as tanggal_kuartal
  {%- else -%}
    select unnest(generate_series(
        date_trunc('quarter', {{ tgl_mulai }})
            - interval {{ jumlah_kuartal - 1 }} quarter,
        date_trunc('quarter', {{ tgl_mulai }}),
        interval 3 month
    ))::date as tanggal_kuartal
  {%- endif -%}
{% endmacro %}


{# ---- persentil sembarang (0-1) ---- #}
{% macro persentil(kolom, p) %}
  {%- if target.type == 'bigquery' -%}
    approx_quantiles({{ kolom }}, 100)[offset({{ (p * 100) | int }})]
  {%- else -%}
    approx_quantile({{ kolom }}, {{ p }})
  {%- endif -%}
{% endmacro %}
