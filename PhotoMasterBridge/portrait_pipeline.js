const {app,action,constants,imaging}=require("photoshop");
const uxp=require("uxp");
const {pathKey,getExistingEntry,ensureFolder,createWritableFile}=require("./file_access.js");

module.exports=function createPipeline(addLog) {
  async function selectLayerRgb(layerId) {
    await play(
      [
        { _obj: "select", _target: [{ _ref: "layer", _id: layerId }], makeVisible: false },
        {
          _obj: "select",
          _target: [
            { _ref: "channel", _enum: "channel", _value: "RGB" },
            { _ref: "layer", _id: layerId },
          ],
          makeVisible: false,
        },
      ],
      {}
    );
  }

  const binary = uxp.storage.formats && uxp.storage.formats.binary;
  const srgb = "sRGB IEC61966-2.1";

  async function play(commands, options={}) {
    const replies = await action.batchPlay(commands, options);
    for (const result of replies) {
      if (result && result._obj === "error") throw new Error(result.message || "Photoshop từ chối thao tác");
    }
    return replies;
  }

  async function pixels(path,doc,components,write) {
    const buf = new Uint8Array(await (await getExistingEntry(path)).read({format:binary}));
    if (buf.length !== doc.width*doc.height*components) throw Error("Kích thước dữ liệu không khớp ảnh gốc");
    const data = await imaging.createImageDataFromBuffer(buf,{
      width:doc.width,height:doc.height,components,
      colorSpace:components===1?"Grayscale":"RGB",
      colorProfile:components===1?"Gray Gamma 2.2":srgb
    });
    try { await write(data); } finally { data.dispose(); }
  }

  async function nativeSelection(doc,path) {
    await play([{_obj:"autoCutout",sampleAllLayers:false}]);
    if (!doc.selection.bounds) throw Error("Vùng chọn trống");
    const {imageData,sourceBounds:b} = await imaging.getSelection({documentID:doc.id});
    try {
      const raw = await imageData.getData({chunky:true});
      if (raw.length !== imageData.width*imageData.height || raw.BYTES_PER_ELEMENT!==1)
        throw Error("Định dạng mask không hỗ trợ");
      await (await createWritableFile(path)).write(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength),{format:binary});
      return {x:b.left,y:b.top,w:imageData.width,h:imageData.height};
    } finally { imageData.dispose(); }
  }

  async function maskSelection(doc) {
    await play([{_obj:"make",new:{_class:"channel"},at:{_ref:"channel",_enum:"channel",_value:"mask"},
                 using:{_enum:"userMaskEnabled",_value:"revealSelection"}}]);
    await doc.selection.deselect();
  }

  async function rasterCopy(layer,name) {
    const copy = await layer.duplicate();
    await selectLayerRgb(copy.id);
    await play([{_obj:"rasterizeLayer",_target:[{_ref:"layer",_id:copy.id}]}]);
    const raster = app.activeDocument.activeLayers[0];
    raster.name = name;
    return raster;
  }

  async function cafLayer(doc,c,check) {
    check();
    const layer=await doc.createLayer({name:"PM · CAF"});
    const write=imageData=>imaging.putPixels({
      documentID:doc.id,layerID:layer.id,imageData,replace:true});
    if (c.cafSelection) {
      // Use the current composite, including edits. Only the new raster layer is filled.
      const data=await readArea(doc,{left:0,top:0,right:doc.width,bottom:doc.height});
      try { await write(data); } finally { data.dispose(); }
      await selectLayerRgb(layer.id);
      await pixels(c.cafSelection,doc,1,imageData=>imaging.putSelection({
        documentID:doc.id,imageData,replace:true}));
      if (!doc.selection.bounds) throw Error("Mask CAF trống");
      check();
      await play([{_obj:"fill",using:{_enum:"fillContents",_value:"contentAware"},
        opacity:{_unit:"percentUnit",_value:100},mode:{_enum:"blendMode",_value:"normal"},colorAdaptation:true}]);
      await doc.selection.deselect();
      if (c.previewPath && c.cafCachePath) {
        // Cache before applying the mask. Replaying the flattened preview would feather twice.
        check();
        try {
          const patch=await readArea(doc,{left:0,top:0,right:doc.width,bottom:doc.height},layer.id);
          try {
            const raw=await patch.getData({chunky:true});
            if (raw.byteLength!==doc.width*doc.height*3) throw Error("Sai kích thước lớp CAF");
            const buf=raw.byteLength===raw.buffer.byteLength ? raw.buffer :
              raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength);
            await (await createWritableFile(c.cafCachePath)).write(buf,{format:binary});
          } finally { patch.dispose(); }
        } catch (err) {
          check();
          addLog("Không giữ được lớp CAF cho F2: "+err.message,"warn");
        }
      }
    } else {
      await pixels(c.cafPatch,doc,3,write);
    }
    check();
    await pixels(c.cafBlend,doc,1,imageData=>imaging.putSelection({
      documentID:doc.id,imageData,replace:true}));
    await selectLayerRgb(layer.id);
    await maskSelection(doc);
  }

  async function sharpenEyes(doc,subject,c) {
    const layer = await rasterCopy(subject,"PM · Nét mắt");
    if (c.maskPath) {
      await play([{_obj:"delete",_target:[{_ref:"channel",_enum:"channel",_value:"mask"}],apply:true}]);
    }
    const span = Math.round(c.spec.w*c.eyeDist_pc);
    const angle = Math.atan2((c.rightEyeY-c.leftEyeY)*c.sourceH,(c.rightEyeX-c.leftEyeX)*c.sourceW)-c.rotation*Math.PI/180;
    await play([{_obj:"unsharpMask",amount:{_unit:"percentUnit",_value:52},
      radius:{_unit:"pixelsUnit",_value:Math.max(.4,Math.min(1.6,span/300))},threshold:3}]);
    for (const sign of [-1,1]) {
      const x=c.spec.w*(.5+c.shift)+sign*span*.5*Math.cos(angle);
      const y=Math.round(c.spec.h*c.eyeY_pc)+sign*span*.5*Math.sin(angle);
      await doc.selection.selectEllipse({left:x-.32*span,top:y-.19*span,right:x+.32*span,bottom:y+.19*span},
        sign<0?constants.SelectionType.REPLACE:constants.SelectionType.EXTEND,Math.max(1,.08*span),true);
    }
    await maskSelection(doc);
    await selectLayerRgb(layer.id);
  }

  // The application provides intent and alpha, never arbitrary action descriptors.
  async function nativeAdjustment(doc,item,loadSelection) {
    const amount=item.amount;
    if (!Number.isInteger(amount) || Math.abs(amount)>100)
      throw Error("Mức chỉnh vùng ngoài giới hạn");
    let type;
    if (item.operation==="exposureCurve") {
      const gain=1+amount/100;
      const point=(horizontal,vertical)=>({_obj:"paint",horizontal,vertical});
      const curve=[point(0,0)];
      if (gain>1) curve.push(point(Math.round(255/gain),255));
      curve.push(point(255,Math.round(255*Math.min(1,gain))));
      type={_obj:"curves",presetKind:{_enum:"presetKindType",_value:"presetKindCustom"},
        adjustment:[{_obj:"curvesAdjustment",channel:{_ref:"channel",_enum:"channel",_value:"composite"},curve}]};
    } else if (item.operation==="saturation") {
      type={_obj:"hueSaturation",presetKind:{_enum:"presetKindType",_value:"presetKindCustom"},
        colorize:false,adjustment:[{_obj:"hueSatAdjustmentV2",hue:0,saturation:amount,lightness:0}]};
    } else throw Error("Không hỗ trợ mục tiêu chỉnh vùng");
    await loadSelection();
    await play([{_obj:"make",_target:[{_ref:"adjustmentLayer"}],
      using:{_obj:"adjustmentLayer",name:"PM · "+item.name,type}}]);
    const layer=doc.activeLayers[0];
    const getMask=async()=> (await play([{_obj:"get",_target:[
      {_property:"hasUserMask"},{_ref:"layer",_id:layer.id}]}]))[0].hasUserMask;
    // The default Photoshop preference creates the mask from the selection.
    if (!(await getMask())) {
      await loadSelection();
      await maskSelection(doc);
      if (!(await getMask())) throw Error("Không tạo được mask cho "+item.name);
    } else {
      await doc.selection.deselect();
    }
    return layer;
  }

  async function readArea(doc,sourceBounds,layerID) {
    const request={documentID:doc.id,sourceBounds,componentSize:8,
      colorSpace:"RGB",colorProfile:srgb,applyAlpha:true};
    if (layerID!=null) request.layerID=layerID;
    const {imageData}=await imaging.getPixels(request);
    if (imageData.components!==3 || imageData.width!==sourceBounds.right-sourceBounds.left ||
        imageData.height!==sourceBounds.bottom-sourceBounds.top) {
      imageData.dispose();
      throw Error("Không đọc đủ điểm ảnh từ Photoshop");
    }
    return imageData;
  }

  async function blurRegion(doc,layer,item) {
    if (!Number.isInteger(item.amount) || item.amount<1 || item.amount>100)
      throw Error("Bán kính làm mịn không hợp lệ");
    const pad=3*Math.ceil(item.amount/10);
    const left=Math.max(0,item.left-pad),top=Math.max(0,item.top-pad);
    const imageData=await readArea(doc,{left,top,right:Math.min(doc.width,item.left+item.width+pad),
      bottom:Math.min(doc.height,item.top+item.height+pad)});
    try {
      await imaging.putPixels({documentID:doc.id,layerID:layer.id,imageData,targetBounds:{left,top},replace:true});
    } finally { imageData.dispose(); }
    await selectLayerRgb(layer.id);
    await play([{_obj:"gaussianBlur",radius:{_unit:"pixelsUnit",_value:item.amount/10}}]);
  }

  // Inverse displacement comes from Python, source RGB comes from Photoshop itself.
  // Read and paint strips so a large document does not require a full-size JS frame.
  async function warpShoulders(doc,base,layer,item,check) {
    const {gridWidth:w,gridHeight:h,left,top,width,height}=item;
    if (![w,h].every(n=>Number.isInteger(n)&&n>0&&n<=2048)) throw Error("Sai lưới vai");
    const raw=await (await getExistingEntry(item.grid)).read({format:binary});
    if (raw.byteLength!==8*w*h) throw Error("Thiếu dữ liệu lưới vai");
    const field=new Float32Array(raw);
    const sx=doc.width/w, sy=doc.height/h;
    const clamp=(v,max)=>Math.min(max,Math.max(0,v));
    for (let row=0; row<height; row+=128) {
      check();
      const rows=Math.min(128,height-row), n=width*rows;
      const coords=new Float32Array(n*2);
      let minY=doc.height,maxY=0;
      for (let y=0;y<rows;y++) {
        const v=clamp((top+row+y+.5)/sy-.5,h-1),iy=Math.floor(v),fy=v-iy;
        for (let x=0;x<width;x++) {
          const u=clamp((left+x+.5)/sx-.5,w-1),ix=Math.floor(u),fx=u-ix;
          const a=2*(iy*w+ix),b=a+(ix+1<w?2:0),dy=iy+1<h?2*w:0;
          for (let k=0;k<2;k++) {
            const d=((1-fx)*field[a+k]+fx*field[b+k])*(1-fy)
              +((1-fx)*field[a+dy+k]+fx*field[b+dy+k])*fy;
            if (!Number.isFinite(d)) throw Error("Lưới vai không hợp lệ");
            const t=k?clamp(top+row+y+d*sy,doc.height-1):clamp(left+x+d*sx,doc.width-1);
            coords[2*(y*width+x)+k]=t;
            if (k) {minY=Math.min(minY,t);maxY=Math.max(maxY,t);}
          }
        }
      }
      const start=Math.floor(minY),end=Math.min(doc.height,Math.floor(maxY)+2);
      const input=await readArea(doc,{left:0,top:start,right:doc.width,bottom:end},base.id);
      const out=new Uint8Array(n*3);
      try {
        const src=await input.getData({chunky:true});
        for(let i=0;i<n;i++) {
          const x=coords[2*i],y=coords[2*i+1]-start;
          const ix=Math.floor(x),iy=Math.floor(y),fx=x-ix,fy=y-iy;
          const a=3*(iy*doc.width+ix),b=a+(ix+1<doc.width?3:0),dy=iy+1<end-start?3*doc.width:0;
          for(let k=0;k<3;k++) out[i*3+k]=Math.round(
            ((1-fx)*src[a+k]+fx*src[b+k])*(1-fy)+((1-fx)*src[a+dy+k]+fx*src[b+dy+k])*fy);
        }
      } finally { input.dispose(); }
      const imageData=await imaging.createImageDataFromBuffer(out,{
        width,height:rows,components:3,colorSpace:"RGB",colorProfile:srgb});
      try {
        await imaging.putPixels({documentID:doc.id,layerID:layer.id,imageData,
          targetBounds:{left,top:top+row},replace:row===0});
      } finally {imageData.dispose();}
    }
  }

  // Keep the base and masked patches together inside the portrait Smart Object.
  async function addRegions(doc,base,regions,check) {
    const ids=[base.id];
    for(const item of regions) {
      check();
      const {left,top,width,height}=item;
      if (![left,top,width,height].every(Number.isInteger) || left<0 || top<0 ||
          width<1 || height<1 || left+width>doc.width || top+height>doc.height)
        throw Error("Vùng chỉnh nằm ngoài ảnh");
      const bounds={left,top};
      const size={width,height};
      const loadSelection=()=>pixels(item.alpha,size,1,imageData=>imaging.putSelection({
        documentID:doc.id,imageData,targetBounds:bounds,replace:true}));
      let layer;
      if (item.operation && !["shoulderWarp","blur"].includes(item.operation)) {
        layer=await nativeAdjustment(doc,item,loadSelection);
      } else {
        layer=await doc.createLayer({name:"PM · "+item.name});
        if (item.operation==="shoulderWarp") await warpShoulders(doc,base,layer,item,check);
        else if (item.operation==="blur") await blurRegion(doc,layer,item);
        else await pixels(item.rgb,size,3,imageData=>imaging.putPixels({
          documentID:doc.id,layerID:layer.id,imageData,targetBounds:bounds,replace:true}));
        await loadSelection();
        await maskSelection(doc);
      }
      await selectLayerRgb(layer.id);
      layer.opacity=item.opacity;
      layer.visible=item.visible;
      ids.push(layer.id);
    }
    await play(ids.map((id,i)=>({_obj:"select",_target:[{_ref:"layer",_id:id}],
      ...(i?{selectionModifier:{_enum:"selectionModifierType",_value:"addToSelection"}}:{}),
      makeVisible:false})));
    if (doc.activeLayers.length!==ids.length) throw Error("Không nhóm được các lớp chỉnh vùng");
  }

  async function renderPortrait(ctx,c,check) {
    const doc = ctx.doc;
    if (c.maskPath) addLog(c.engine || "Select Subject");
    await UXP_LIB.unlock_layer(ctx);
    await selectLayerRgb(ctx.subjectLayer.id);
    if (c.correction) await pixels(c.correction,doc,3,imageData=>imaging.putPixels({
      documentID:doc.id,layerID:ctx.subjectLayer.id,imageData,replace:true}));
    ctx.progress?.(0.35,"Chỉnh chân dung");
    if (c.regions?.length) await addRegions(doc,ctx.subjectLayer,c.regions,check);
    await play([{_obj:"newPlacedLayer"}]);
    const subject = ctx.subjectLayer = doc.activeLayers[0];
    subject.name = "PM · Chân dung";
    if (c.maskPath) {
      await pixels(c.maskPath,doc,1,imageData=>imaging.putSelection({documentID:doc.id,imageData,replace:true}));
      await maskSelection(doc);
      await selectLayerRgb(subject.id);
    }
    check();
    ctx.progress?.(0.55,"Căn khung");
    await UXP_LIB.calc_eye_transform(ctx,c);
    await UXP_LIB.apply_eye_transform(ctx);
    await doc.resizeCanvas(c.spec.w,c.spec.h,constants.AnchorPosition.TOPLEFT);
    await UXP_LIB.set_dpi(ctx,c);
    if (doc.width!==c.spec.w || doc.height!==c.spec.h || Math.abs(doc.resolution-c.dpi)>.1)
      throw Error("Sai kích thước hoặc DPI sau khi căn khung");
    if (c.maskPath) await UXP_LIB.fill_bg_layer(ctx,c);
    check();
    await selectLayerRgb(subject.id);
    if (c.sharp) await sharpenEyes(doc,subject,c);
    if (c.bright || c.contrast) {
      await play([{_obj:"make",_target:[{_ref:"adjustmentLayer"}],using:{_obj:"adjustmentLayer",
        name:"PM · Sáng và tương phản",group:!!c.maskPath,
        type:{_obj:"brightnessEvent",brightness:c.bright,center:c.contrast,useLegacy:false}}}]);
      if (c.maskPath) {
        // Clip both upper layers to the same portrait base so the fill stays unchanged.
        const adj=doc.activeLayers[0];
        const eyes=doc.layers[1];
        if (c.sharp && !eyes.isClippingMask) eyes.isClippingMask=true;
        if (!adj.isClippingMask) adj.isClippingMask=true;
      }
    }
    if (c.cafBlend) {
      await selectLayerRgb(doc.layers[0].id);
      ctx.progress?.(0.75,"Bù mép CAF");
      await cafLayer(doc,c,check);
    }
  }

  async function processCopy(ctx,c,check,execution) {
    const source=ctx.doc;
    if (!source || source.id!==c.expectedId) throw Error("Ảnh nguồn đã thay đổi");
    const state=source.activeHistoryState.id;
    if (!Number.isInteger(state)) throw Error("Không đọc được lịch sử ảnh nguồn");
    if (c.state!=null && state!==c.state) throw Error("Ảnh vừa thay đổi. Vui lòng lấy lại từ PS.");
    const doc=await source.duplicate("PM_"+Date.now(),true);
    if (!doc || doc.id===source.id) throw Error("Không tạo được bản sao");
    let keep=false, reopen=null;
    try {
      await execution.hostControl.registerAutoCloseDocument(doc.id);
      ctx.progress?.(0.15,"Chuẩn bị bản sao");
      if (app.activeDocument.id!==doc.id) throw Error("Không kích hoạt được bản sao");
      ctx.doc=doc;
      if (doc.selection.bounds) await doc.selection.deselect();
      if (doc.mode!==constants.DocumentMode.RGB) await doc.changeMode(constants.ChangeMode.RGB);
      if (doc.bitsPerChannel!==constants.BitsPerChannelType.EIGHT)
        doc.bitsPerChannel=constants.BitsPerChannelType.EIGHT;
      if (c.srgb || c.correction) {
        let profile="";
        try { profile=doc.colorProfileName; } catch (_) {}
        if (profile!==srgb) await doc.convertProfile(srgb,constants.Intent.RELATIVECOLORIMETRIC,true,true);
      }
      if (doc.layers.length!==1 || !doc.layers[0].isBackgroundLayer) await doc.flatten();
      check();
      if (c.backupPath) {
        if (c.quick && Math.max(doc.width,doc.height)>1280) {
          const factor=1280/Math.max(doc.width,doc.height);
          await doc.resizeImage(Math.max(1,Math.round(doc.width*factor)),Math.max(1,Math.round(doc.height*factor)));
        }
        if (!c.selectionOnly || !c.maskPath) await doc.saveAs.png(await createWritableFile(c.backupPath),{compression:1},true);
        let selection=null;
        if (c.maskPath) {
          ctx.progress?.(0.55,"Tách chủ thể");
          try { selection=await nativeSelection(doc,c.maskPath); }
          catch(e) { check(); addLog("Select Subject: "+e.message,"warn"); }
        }
        ctx.result=JSON.stringify({state,selection});
      } else {
        if (doc.width!==c.sourceW || doc.height!==c.sourceH) throw Error("Ảnh gốc đã thay đổi kích thước");
        await renderPortrait(ctx,c,check);
        check();
        ctx.progress?.(0.9,c.previewPath?"Dựng thử":"Lưu ảnh");
        if (c.previewPath) {
          await doc.flatten();
          await doc.saveAs.png(await createWritableFile(c.previewPath),{compression:1},true);
        } else {
          const folder=await ensureFolder(c.folder);
          if (c.psd) {
            const psd=await folder.createFile(c.base+".psd",{overwrite:false});
            await doc.saveAs.psd(psd,{layers:true,embedColorProfile:true},true);
          }
          check();
          const jpg=await folder.createFile(c.base+".jpg",{overwrite:false});
          await doc.saveAs.jpg(jpg,{quality:12,embedColorProfile:true},true);
          ctx.result=jpg.nativePath;
          if (c.reopen) reopen=jpg;
          if (c.keep) {
            await execution.hostControl.unregisterAutoCloseDocument(doc.id);
            keep=true;
          }
        }
      }
    } finally {
      if (!keep) await doc.closeWithoutSaving();
    }
    if (reopen) await app.open(reopen);
  }

  async function portraitJob(ctx,c,check,execution) {
    if (c.quick && c.backupPath && ctx.doc && imaging?.getPixels) {
      const doc=ctx.doc;
      const scale=Math.min(1,1280/Math.max(doc.width,doc.height));
      const w=Math.max(1,Math.round(doc.width*scale)), h=Math.max(1,Math.round(doc.height*scale));
      try {
        const state = doc.activeHistoryState.id;
        if (doc.id!==c.expectedId || c.state!==state) throw Error("Ảnh vừa thay đổi");
        const pixels=await imaging.getPixels({documentID:doc.id,componentSize:8,
          colorSpace:"RGB",colorProfile:srgb,applyAlpha:true,targetSize:{width:w,height:h}});
        const data=pixels.imageData;
        try {
          if (data.width!==w || data.height!==h || data.components!==3) throw Error("Ảnh có vùng trong suốt");
          const bytes=await data.getData({chunky:true});
          if (bytes.byteLength!==w*h*3) throw Error("Thiếu dữ liệu RGB");
          check();
          await (await createWritableFile(c.backupPath)).write(
            bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),{format:binary});
          ctx.result=JSON.stringify({rgb:true,w,h,state});
          return;
        } finally { data.dispose(); }
      } catch (err) {
        check();
        addLog("Chuyển sang xem trước bằng PNG: "+err.message,"warn");
      }
    }
    if (!c.batchSource) return processCopy(ctx,c,check,execution);
    const ids=Array.from(app.documents,d=>d.id);
    await UXP_LIB.open_src(ctx,{srcPath:c.batchSource});
    const source=ctx.doc;
    const owned=!ids.includes(source.id);
    try {
      if (!owned) throw Error("Tệp đang mở trong PS. Dùng chế độ ảnh hiện hành.");
      await execution.hostControl.registerAutoCloseDocument(source.id);
      await processCopy(ctx,{...c,expectedId:source.id,state:null},check,execution);
    } finally {
      if (owned) await source.closeWithoutSaving();
    }
  }

  // A mask may only be read back from a scratch document created by this panel.
  // Never close a document using an untrusted ID alone.
  const masks = new Map();
  async function startMask(ctx,c,check,execution) {
    const source=ctx.doc;
    if (!source || source.id!==c.expectedId || source.activeHistoryState.id!==c.state ||
        source.width!==c.w || source.height!==c.h || !c.ticket || masks.has(c.ticket))
      throw Error("Ảnh nguồn đã thay đổi. Hãy lấy lại ảnh.");
    if (!imaging?.getLayerMask || !imaging?.putLayerMask) throw Error("Photoshop chưa hỗ trợ đọc và ghi mask.");
    for (const [id, m] of masks) {
      if (!Array.from(app.documents).some(d=>d.id===m.copy)) masks.delete(id);
    }
    const doc=await source.duplicate("PM Mask "+c.ticket.slice(0,8),true);
    if (!doc || doc.id===source.id) throw Error("Không tạo được bản sao mask.");
    let keep=false;
    try {
      await execution.hostControl.registerAutoCloseDocument(doc.id);
      if (doc.id!==app.activeDocument.id) throw Error("Không kích hoạt được bản sao.");
      if (doc.selection.bounds) await doc.selection.deselect();
      if (doc.mode!==constants.DocumentMode.RGB) await doc.changeMode(constants.ChangeMode.RGB);
      if (doc.bitsPerChannel!==constants.BitsPerChannelType.EIGHT)
        doc.bitsPerChannel=constants.BitsPerChannelType.EIGHT;
      const work={doc};
      await UXP_LIB.unlock_layer(work);
      const layer=work.subjectLayer;
      layer.name="PM · "+String(c.name || "Chủ thể").slice(0,60);
      await pixels(c.path,doc,1,imageData=>imaging.putLayerMask({
        documentID:doc.id,layerID:layer.id,kind:"user",imageData,replace:true}));
      await play([{_obj:"select",_target:[{_ref:"channel",_enum:"channel",_value:"mask"}],
                   makeVisible:false}]);
      check();
      const m={copy:doc.id,layer:layer.id,source:source.id,state:c.state,w:c.w,h:c.h,
               initial:doc.activeHistoryState.id};
      await execution.hostControl.unregisterAutoCloseDocument(doc.id);
      masks.set(c.ticket,m);
      keep=true;
      ctx.result=JSON.stringify(m);
    } finally { if (!keep) await doc.closeWithoutSaving(); }
  }
  function maskPair(c) {
    const m=masks.get(c.ticket);
    if (!m || m.copy!==c.copy || m.layer!==c.layer || m.source!==c.source || m.state!==c.state)
      throw Error("Phiên sửa mask không còn khớp.");
    const docs=Array.from(app.documents);
    return {m,source:docs.find(d=>d.id===m.source),doc:docs.find(d=>d.id===m.copy)};
  }
  async function readMask(ctx,c,check) {
    const {m,source,doc}=maskPair(c);
    if (!source || source.activeHistoryState.id!==m.state || !doc || doc.id!==app.activeDocument.id ||
        doc.width!==m.w || doc.height!==m.h || !Array.from(doc.layers).some(l=>l.id===m.layer))
      throw Error("Chọn đúng bản PM Mask. Không đổi ảnh nguồn, kích thước hoặc xóa lớp mask.");
    const revision=doc.activeHistoryState.id;
    const request={documentID:m.copy,layerID:m.layer,kind:"user",
      sourceBounds:{left:0,top:0,right:m.w,bottom:m.h}};
    if (c.sample) request.targetSize=m.w>=m.h ? {width:Math.min(m.w,400)} : {height:Math.min(m.h,400)};
    const {imageData:data,sourceBounds:b}=await imaging.getLayerMask(request);
    if (!data) throw Error("Không tìm thấy Layer Mask.");
    try {
      const w=data.width,h=data.height;
      if (data.components!==1 || (!c.sample && (w!==m.w || h!==m.h || b?.left || b?.top)))
        throw Error("Mask không phủ đúng khung ảnh.");
      const raw=await data.getData({chunky:true});
      if (raw.byteLength!==w*h || doc.activeHistoryState.id!==revision)
        throw Error("Mask đã thay đổi hoặc sai định dạng.");
      check();
      await (await createWritableFile(c.path)).write(
        raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength),{format:binary});
      if (!c.sample) m.read=revision;
      ctx.result=JSON.stringify({copy:m.copy,layer:m.layer,revision,w,h});
    } finally { data.dispose(); }
  }
  async function finishMask(ctx,c,check) {
    const {m,source,doc}=maskPair(c);
    const valid=source && source.activeHistoryState.id===m.state;
    if (c.apply && (!valid || !doc || doc.id!==app.activeDocument.id ||
        !Number.isInteger(m.read) || c.revision!==m.read || m.read!==doc.activeHistoryState.id))
      throw Error("Ảnh hoặc mask vừa đổi. Chưa áp dụng.");
    check();
    const close=doc && (c.apply || (Number.isInteger(m.initial) && m.initial===doc.activeHistoryState.id));
    if (close) await doc.closeWithoutSaving();
    if (source) app.activeDocument=source;
    masks.delete(c.ticket);
    ctx.result=JSON.stringify({applied:!!c.apply,kept:!!doc && !close});
  }

  function activeInfo() {
    const count = app.documents.length;
    if (!count) return {bridge:8,count:0,id:0,name:""};
    const doc = app.activeDocument;
    if (!doc || !doc.id) throw new Error("Photoshop chưa sẵn sàng");
    return {bridge:8,count,id:doc.id,name:doc.name,width:doc.width,height:doc.height,history:doc.activeHistoryState?.id};
  }

  // Read metadata only. No modal commands or JPEG writes during idle checks.
  const UXP_LIB = {
    portrait: portraitJob,
    mask_start:startMask, mask_read:readMask, mask_finish:finishMask,
    async read_selection(ctx,c,check) {
      const doc=ctx.doc;
      if (!doc || doc.id!==c.expectedId || doc.activeHistoryState.id!==c.state)
        throw Error("Ảnh đã thay đổi. Hãy tạo lại mask.");
      if (!doc.selection.bounds) throw Error("Chưa có vùng chọn trong Photoshop.");
      const {imageData,sourceBounds:b}=await imaging.getSelection({documentID:doc.id});
      if (!imageData) throw Error("Photoshop không trả về vùng chọn.");
      try {
        const raw=await imageData.getData({chunky:true,fullRange:true});
        check();
        if (raw.length!==imageData.width*imageData.height) throw Error("Sai dữ liệu vùng chọn");
        const max=raw.BYTES_PER_ELEMENT===2?65535:1;
        const bytes=raw.BYTES_PER_ELEMENT===1?raw:
          Uint8Array.from(raw,v=>Math.round(Math.max(0,Math.min(1,v/max))*255));
        if (!bytes.some(v=>v)) throw Error("Vùng chọn trống.");
        await (await createWritableFile(c.path)).write(
          bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),{format:binary});
        if (activeInfo().id!==doc.id || doc.activeHistoryState.id!==c.state)
          throw Error("Tài liệu đã thay đổi.");
        ctx.result=JSON.stringify({id:doc.id,state:c.state,width:doc.width,height:doc.height,
          x:b.left,y:b.top,w:imageData.width,h:imageData.height});
      } finally {imageData.dispose();}
    },
    async open_src(ctx, config) {
      if (!config.srcPath) return;
      const entry = await getExistingEntry(config.srcPath);
      if (!entry || !entry.isFile) throw new Error("Không đọc được file ảnh đã chọn");
      const wanted=pathKey(config.srcPath);
      function matches(doc) {
        try { return pathKey(doc.path)===wanted; } catch (_) { return false; }
      }
      const before=Array.from(app.documents);
      const existing=before.find(matches);
      let opened=existing;
      if (!opened) {
        const result=await app.open(entry);
        opened=Array.isArray(result)?result[0]:result;
        if (!opened?.id) {
          opened=Array.from(app.documents).find(matches);
        }
      }
      if (!opened?.id) throw Error("Photoshop chưa mở được "+config.srcPath);
      if (activeInfo().id!==opened.id) app.activeDocument=opened;
      if (activeInfo().id!==opened.id) throw Error("Không kích hoạt được tab "+opened.name);
      ctx.doc = opened;
    },

    async require_doc(ctx) {
      if (!ctx.doc && app.documents.length > 0) ctx.doc = app.activeDocument;
      if (!ctx.doc) throw new Error("Không có tài liệu đang mở trong Photoshop");
    },

    async set_dpi(ctx, config) {
      const doc = ctx.doc;
      try {
        await doc.resizeImage(doc.width, doc.height, config.dpi, constants.ResampleMethod.NONE);
      } catch (_) {
        await play(
          [
            {
              _obj: "imageSize",
              resolution: { _unit: "densityUnit", _value: config.dpi },
              scaleStyles: true,
              constrainProportions: true,
            },
          ],
          {}
        );
      }
    },

    async unlock_layer(ctx) {
      const doc = ctx.doc;
      let active = doc.activeLayers[0] || doc.layers[0];
      if (active && active.isBackgroundLayer) {
        await play(
          [
            {
              _obj: "set",
              _target: [{ _ref: "layer", _property: "background" }],
              to: { _obj: "layer", name: "Chu_The" },
            },
          ],
          {}
        );
        active = doc.activeLayers[0] || doc.layers[0];
      }
      if (active) {
        active.name = "Chu_The";
        ctx.subjectLayer = active;
      }
    },

    async calc_eye_transform(ctx, config) {
      const doc = ctx.doc;
      const s = config.spec;
      const w = doc.width;
      const h = doc.height;
      const x1 = config.leftEyeX * w;
      const y1 = config.leftEyeY * h;
      const x2 = config.rightEyeX * w;
      const y2 = config.rightEyeY * h;
      const Mx = (x1 + x2) / 2;
      const My = (y1 + y2) / 2;
      const curDist = Math.hypot(x2 - x1, y2 - y1);
      if (curDist < 1) throw new Error("Khoảng cách 2 mắt quá nhỏ");
      ctx.eye = {
        Mx,
        My,
        scale: (Math.round(s.w * config.eyeDist_pc) / curDist) * 100,
        angle: config.rotation,
        dx: s.w * (.5 + config.shift) - Mx,
        dy: Math.round(s.h * config.eyeY_pc) - My,
      };
    },

    async apply_eye_transform(ctx) {
      const e = ctx.eye;
      await play(
        [
          {
            _obj: "transform",
            _target: [{ _ref: "layer", _enum: "ordinal", _value: "targetEnum" }],
            freeTransformCenterState: { _enum: "quadCenterState", _value: "QCSIndependent" },
            position: {
              _obj: "point",
              horizontal: { _unit: "pixelsUnit", _value: e.Mx },
              vertical: { _unit: "pixelsUnit", _value: e.My },
            },
            offset: {
              _obj: "offset",
              horizontal: { _unit: "pixelsUnit", _value: e.dx },
              vertical: { _unit: "pixelsUnit", _value: e.dy },
            },
            width: { _unit: "percentUnit", _value: e.scale },
            height: { _unit: "percentUnit", _value: e.scale },
            angle: { _unit: "angleUnit", _value: -e.angle },
            interfaceIconFrameDimmed: { _enum: "interpolationType", _value: "bicubicAutomatic" },
          },
        ],
        {}
      );
    },

    async fill_bg_layer(ctx, config) {
      const doc = ctx.doc;
      const target = ctx.subjectLayer;
      let r = 255, g = 255, b = 255;
      if (config.bgType !== 0) {
        const hex = String(config.hexColor || "").replace("#", "");
        const pr = parseInt(hex.substring(0, 2), 16);
        const pg = parseInt(hex.substring(2, 4), 16);
        const pb = parseInt(hex.substring(4, 6), 16);
        r = Number.isNaN(pr) ? 39 : pr;
        g = Number.isNaN(pg) ? 114 : pg;
        b = Number.isNaN(pb) ? 208 : pb;
      }

      await play(
        [
          {
            _obj: "make",
            _target: [{ _ref: "contentLayer" }],
            using: {
              _obj: "contentLayer",
              name: "Nen_Moi",
              type: {
                _obj: "solidColorLayer",
                color: { _obj: "RGBColor", red: r, green: g, blue: b },
              },
            },
          },
        ],
        {}
      );

      const bgLayer = doc.activeLayers[0];
      if (!bgLayer || bgLayer.id===target.id) throw Error("Không tạo được nền mới");
      if (bgLayer && target) {
        await bgLayer.move(target, constants.ElementPlacement.PLACEAFTER);
        await selectLayerRgb(target.id);
      }
    },

    async doc_info(ctx, config) {
      if (config.returnInfo) {
        ctx.result = JSON.stringify(activeInfo());
        return;
      }
      const count = app.documents.length;
      const name = count > 0 ? app.activeDocument.name : "";
      ctx.result = `${count}|${name}`;
    },

  };

  const UXP_PIPELINES = {BACKUP:["portrait"], PORTRAIT:["portrait"]};

  function expandPlan(items) {
    const plan = [];
    for (const item of items) {
      if (typeof item === "object" && item !== null) {
        const steps = item.pipeline ? UXP_PIPELINES[item.pipeline] : item.steps;
        plan.push({ steps: [...steps], optional_tag: item.optional_tag || "" });
      } else if (UXP_PIPELINES[item]) {
        for (const s of UXP_PIPELINES[item]) {
          plan.push({ steps: [s], optional_tag: "" });
        }
      } else {
        plan.push({ steps: [item], optional_tag: "" });
      }
    }
    return plan;
  }
  return {activeInfo,UXP_LIB,expandPlan};
};
