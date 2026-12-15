<?xml version="1.0" encoding="UTF-8"?>
<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld"
  xmlns:ogc="http://www.opengis.net/ogc" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.opengis.net/sld http://schemas.opengis.net/sld/1.0.0/StyledLayerDescriptor.xsd">
  <NamedLayer><Name>loss_share</Name><UserStyle><Title>Share of forest lost per 1 km cell</Title>
    <FeatureTypeStyle><Rule><RasterSymbolizer><Opacity>1.0</Opacity>
      <ColorMap type="intervals">
        <ColorMapEntry color="#000000" quantity="0" opacity="0" label="kaum Wald (unter 10 ha je km²)"/>
        <ColorMapEntry color="#e4ecd2" quantity="2" label="unter 2 % der Waldfläche verloren"/>
        <ColorMapEntry color="#fee391" quantity="5" label="2–5 %"/>
        <ColorMapEntry color="#fec44f" quantity="10" label="5–10 %"/>
        <ColorMapEntry color="#f57f20" quantity="20" label="10–20 %"/>
        <ColorMapEntry color="#d7301f" quantity="40" label="20–40 %"/>
        <ColorMapEntry color="#7f0000" quantity="101" label="über 40 %"/>
      </ColorMap>
    </RasterSymbolizer></Rule></FeatureTypeStyle>
  </UserStyle></NamedLayer>
</StyledLayerDescriptor>
