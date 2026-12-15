<?xml version="1.0" encoding="UTF-8"?>
<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld"
  xmlns:ogc="http://www.opengis.net/ogc" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.opengis.net/sld http://schemas.opengis.net/sld/1.0.0/StyledLayerDescriptor.xsd">
  <NamedLayer><Name>forest_status</Name><UserStyle><Title>Forest status / year of canopy loss</Title>
    <FeatureTypeStyle><Rule><RasterSymbolizer><Opacity>1.0</Opacity>
      <ColorMap type="values">
        <ColorMapEntry color="#000000" quantity="0" opacity="0" label="kein Wald"/>
        <ColorMapEntry color="#dbe5c0" quantity="1" opacity="0.9" label="Wald ohne Kronenverlust"/>
        <ColorMapEntry color="#bfe9f7" quantity="2017" label="Kronenverlust 2017 (Sep–Dez)"/>
        <ColorMapEntry color="#8fd3f0" quantity="2018" label="Kronenverlust 2018"/>
        <ColorMapEntry color="#5cb6e6" quantity="2019" label="Kronenverlust 2019"/>
        <ColorMapEntry color="#3a95d8" quantity="2020" label="Kronenverlust 2020"/>
        <ColorMapEntry color="#3b70c8" quantity="2021" label="Kronenverlust 2021"/>
        <ColorMapEntry color="#474db5" quantity="2022" label="Kronenverlust 2022"/>
        <ColorMapEntry color="#55309c" quantity="2023" label="Kronenverlust 2023"/>
        <ColorMapEntry color="#4b157a" quantity="2024" label="Kronenverlust 2024"/>
        <ColorMapEntry color="#2a0845" quantity="2025" label="Kronenverlust 2025 (Jan–Okt)"/>
      </ColorMap>
    </RasterSymbolizer></Rule></FeatureTypeStyle>
  </UserStyle></NamedLayer>
</StyledLayerDescriptor>
