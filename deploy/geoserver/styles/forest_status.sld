<?xml version="1.0" encoding="UTF-8"?>
<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld"
  xmlns:ogc="http://www.opengis.net/ogc" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.opengis.net/sld http://schemas.opengis.net/sld/1.0.0/StyledLayerDescriptor.xsd">
  <NamedLayer><Name>forest_status</Name><UserStyle><Title>Forest status / year of canopy loss</Title>
    <FeatureTypeStyle><Rule><RasterSymbolizer><Opacity>1.0</Opacity>
      <ColorMap type="values">
        <ColorMapEntry color="#000000" quantity="0" opacity="0" label="kein Wald"/>
        <ColorMapEntry color="#a7c957" quantity="1" opacity="0.6" label="Wald ohne Kronenverlust"/>
        <ColorMapEntry color="#fff3b0" quantity="2017" label="Kronenverlust 2017 (Sep–Dez)"/>
        <ColorMapEntry color="#ffd166" quantity="2018" label="Kronenverlust 2018"/>
        <ColorMapEntry color="#f8961e" quantity="2019" label="Kronenverlust 2019"/>
        <ColorMapEntry color="#f3722c" quantity="2020" label="Kronenverlust 2020"/>
        <ColorMapEntry color="#e63946" quantity="2021" label="Kronenverlust 2021"/>
        <ColorMapEntry color="#c1121f" quantity="2022" label="Kronenverlust 2022"/>
        <ColorMapEntry color="#9d0208" quantity="2023" label="Kronenverlust 2023"/>
        <ColorMapEntry color="#6a040f" quantity="2024" label="Kronenverlust 2024"/>
        <ColorMapEntry color="#370617" quantity="2025" label="Kronenverlust 2025 (Jan–Okt)"/>
      </ColorMap>
    </RasterSymbolizer></Rule></FeatureTypeStyle>
  </UserStyle></NamedLayer>
</StyledLayerDescriptor>
