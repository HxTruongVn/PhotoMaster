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

  async function fillMargins(doc,subject) {
    const layer = await rasterCopy(subject,"PM · Lấp mép");
    await play([{_obj:"set",_target:[{_ref:"channel",_property:"selection"}],
                 to:{_ref:"channel",_enum:"channel",_value:"transparencyEnum"}}]);
    if (doc.selection.solid && doc.selection.bounds && doc.selection.bounds.left===0 &&
        doc.selection.bounds.top===0 && doc.selection.bounds.right===doc.width &&
        doc.selection.bounds.bottom===doc.height) {
      await doc.selection.deselect();
      await layer.delete();
      return;
    }
    await doc.selection.inverse();
    if (!doc.selection.bounds) { await layer.delete(); return; }
    await doc.selection.expand(2);
    await play([{_obj:"fill",using:{_enum:"fillContents",_value:"contentAware"},
      opacity:{_unit:"percentUnit",_value:100},mode:{_enum:"blendMode",_value:"normal"},colorAdaptation:true}]);
    await doc.selection.deselect();
    await layer.move(subject,constants.ElementPlacement.PLACEAFTER);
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

  async function renderPortrait(ctx,c,check) {
    const doc = ctx.doc;
    if (c.maskPath) addLog(c.engine || "Select Subject");
    await UXP_LIB.unlock_layer(ctx);
    await selectLayerRgb(ctx.subjectLayer.id);
    if (c.correction) await pixels(c.correction,doc,3,imageData=>imaging.putPixels({
      documentID:doc.id,layerID:ctx.subjectLayer.id,imageData,replace:true}));
    await play([{_obj:"newPlacedLayer"}]);
    const subject = ctx.subjectLayer = doc.activeLayers[0];
    subject.name = "PM · Chân dung";
    if (c.maskPath) {
      await pixels(c.maskPath,doc,1,imageData=>imaging.putSelection({documentID:doc.id,imageData,replace:true}));
      await maskSelection(doc);
      await selectLayerRgb(subject.id);
    }
    check();
    await UXP_LIB.calc_eye_transform(ctx,c);
    await UXP_LIB.apply_eye_transform(ctx);
    await doc.resizeCanvas(c.spec.w,c.spec.h,constants.AnchorPosition.TOPLEFT);
    await UXP_LIB.set_dpi(ctx,c);
    if (doc.width!==c.spec.w || doc.height!==c.spec.h || Math.abs(doc.resolution-c.dpi)>.1)
      throw Error("Sai kích thước hoặc DPI sau khi căn khung");
    if (c.maskPath) await UXP_LIB.fill_bg_layer(ctx,c);
    else if (c.caf) await fillMargins(doc,subject);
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
          try { selection=await nativeSelection(doc,c.maskPath); }
          catch(e) { check(); addLog("Select Subject: "+e.message,"warn"); }
        }
        ctx.result=JSON.stringify({state,selection});
      } else {
        if (doc.width!==c.sourceW || doc.height!==c.sourceH) throw Error("Ảnh gốc đã thay đổi kích thước");
        await renderPortrait(ctx,c,check);
        check();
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
          ctx.result=JSON.stringify({rgb:true,w,h});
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

  function activeInfo() {
    const count = app.documents.length;
    if (!count) return {bridge:2,count:0,id:0,name:""};
    const doc = app.activeDocument;
    if (!doc || !doc.id) throw new Error("Photoshop chưa sẵn sàng");
    return {bridge:2,count,id:doc.id,name:doc.name,history:doc.activeHistoryState?.id};
  }

  // Read metadata only. No modal commands or JPEG writes during idle checks.
  const UXP_LIB = {
    portrait: portraitJob,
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
