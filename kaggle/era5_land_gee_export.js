// Run in an authorized Google Earth Engine Code Editor project.
// Export only: no claim that this task has already been executed.
// https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_DAILY_AGGR
var locations = [
  ['meteo_fes',34.04,-5.00],['meteo_meknes',33.89,-5.55],
  ['meteo_settat',33.00,-7.62],['meteo_marrakech',31.63,-8.00],
  ['meteo_beni_mellal',32.34,-6.36],['meteo_taounate',34.54,-4.64],
  ['meteo_oujda',34.68,-1.91],['meteo_taza',34.21,-4.01],
  ['meteo_essaouira',31.51,-9.77],['meteo_agadir',30.42,-9.60],
  ['meteo_errachidia',31.93,-4.42],['meteo_chefchaouen',35.17,-5.27]
];
var sites = ee.FeatureCollection(locations.map(function(s) {
  return ee.Feature(ee.Geometry.Point([s[2],s[1]]), {parcel_id:s[0]});
}));
var bands = ['temperature_2m','temperature_2m_min','temperature_2m_max',
  'dewpoint_temperature_2m','surface_pressure','u_component_of_wind_10m',
  'v_component_of_wind_10m','total_precipitation_sum',
  'surface_solar_radiation_downwards_sum',
  'volumetric_soil_water_layer_1','volumetric_soil_water_layer_2'];
var collection = ee.ImageCollection('ECMWF/ERA5_LAND/DAILY_AGGR')
  .filterDate('2020-01-01','2026-01-01').select(bands);
// Map a list to return one FeatureCollection per date, then flatten.
var rows = ee.FeatureCollection(collection.toList(collection.size()).map(function(item) {
  var image = ee.Image(item);
  return image.reduceRegions({collection:sites,reducer:ee.Reducer.first(),scale:11132})
    .map(function(feature) {return feature.set({
      date:image.date().format('YYYY-MM-dd'),source:'ECMWF/ERA5_LAND/DAILY_AGGR',
      source_time:image.get('system:time_start')
    });});
})).flatten();
Export.table.toDrive({collection:rows,description:'OliveSmart_ERA5_Land_2020_2025',fileFormat:'CSV'});
// Native units: temperatures K; pressure Pa; precipitation m/day;
// radiation J/m²/day; wind components m/s; soil water m³/m³.
// Validate units, timestamps, availability delays and known evaporation-band issues
// before merging with the training contract. Soil moisture is a reanalysis estimate,
// not a calibrated sensor observation and not a ground-truth irrigation label.
